# --- Complete app.py with All Features and Final Fixes ---

import os
import requests
import logging
import json
import uuid
from flask import Flask, request, jsonify, render_template, redirect, url_for, session, send_from_directory
from flask_cors import CORS
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from datetime import datetime, timedelta
from sqlalchemy import or_, select
from PIL import Image
from markupsafe import Markup
import markdown
import openai

# --- INITIAL SETUP ---
load_dotenv()

from models import db, User, ChatHistory, AdminDocument, FAQ

# Document processing libraries
import pypdf
import docx
import pandas as pd
from sentence_transformers import SentenceTransformer
import chromadb
from langdetect import detect

app = Flask(__name__, template_folder='templates', static_folder='static')
CORS(app)

# --- REGISTER THE MARKDOWN FILTER ---
@app.template_filter('markdown')
def markdown_filter(text):
    return Markup(markdown.markdown(text, extensions=['fenced_code']))

# --- CONFIGURATION ---
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY')
DB_USER = os.getenv('DB_USER')
DB_PASSWORD = os.getenv('DB_PASSWORD')
DB_HOST = os.getenv('DB_HOST')
DB_NAME = os.getenv('DB_NAME')
app.config['SQLALCHEMY_DATABASE_URI'] = f'mysql+mysqlconnector://{DB_USER}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
ADMIN_EMAIL = os.getenv('ADMIN_EMAIL')

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
PROFILE_UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static/uploads/profiles')
ADMIN_DOCS_FOLDER = os.path.join(BASE_DIR, 'admin_documents')
CHROMA_PERSIST_DIR = os.path.join(BASE_DIR, 'chroma_db')

app.config['UPLOAD_FOLDER'] = PROFILE_UPLOAD_FOLDER
os.makedirs(PROFILE_UPLOAD_FOLDER, exist_ok=True)
os.makedirs(ADMIN_DOCS_FOLDER, exist_ok=True)

# --- LOGGING SETUP ---
logging.basicConfig(filename='app.log', level=logging.INFO,
                    format='%(asctime)s %(levelname)s : %(message)s')

# --- DATABASE & LOGIN MANAGER INITIALIZATION ---
db.init_app(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login_page'

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

# --- AI & VECTOR DB SETUP ---
print("Loading local embedding model...")
embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
print("Model loaded successfully.")
chroma_client = chromadb.PersistentClient(path=CHROMA_PERSIST_DIR)
admin_collection = chroma_client.get_or_create_collection(name="imt_ghaziabad_knowledge_base")


# --- HELPER FUNCTIONS ---
def extract_text_from_file(file_path, file_extension):
    text = ""
    try:
        if file_extension == '.pdf':
            with open(file_path, 'rb') as f:
                reader = pypdf.PdfReader(f)
                for page in reader.pages: text += page.extract_text() if page.extract_text() else ""
        elif file_extension == '.docx':
            doc = docx.Document(file_path)
            for para in doc.paragraphs: text += para.text + "\n"
        elif file_extension in ['.csv', '.xlsx']:
            df = pd.read_excel(file_path) if file_extension == '.xlsx' else pd.read_csv(file_path)
            text = df.to_string()
        elif file_extension == '.json':
            with open(file_path, 'r') as f: text = json.dumps(json.load(f))
        else:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f: text = f.read()
    except Exception as e:
        app.logger.error(f"Error extracting text from {file_path}: {e}")
        return None
    return text

def call_openai_api(system_prompt, user_prompt, lang='en'):
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return "OpenAI API key not configured."
    try:
        client = openai.OpenAI(api_key=api_key)
        lang_instruction = f"Your response MUST be in the same language as the user's question, which is likely {lang}."
        full_system_prompt = f"{system_prompt}\n{lang_instruction}"
        response = client.chat.completions.create(
            model="gpt-4-turbo",
            messages=[
                {"role": "system", "content": full_system_prompt},
                {"role": "user", "content": user_prompt}
            ]
        )
        return response.choices[0].message.content
    except Exception as e:
        app.logger.error(f"OpenAI API error: {e}")
        return "An error occurred while contacting the OpenAI service."


# --- PAGE RENDERING ROUTES ---
@app.route('/')
def index_page(): return render_template('login.html')

@app.route('/chat')
@login_required
def chat_page():
    messages = []
    conversation_id = request.args.get('conv_id')
    if conversation_id:
        statement = select(ChatHistory).where(ChatHistory.user_id == current_user.id, ChatHistory.conversation_id == conversation_id).order_by(ChatHistory.timestamp.asc())
        messages = db.session.execute(statement).scalars().all()
        session['conversation_id'] = conversation_id
    else:
        if 'conversation_id' not in session:
            session['conversation_id'] = str(uuid.uuid4())
    return render_template('chat.html', user=current_user, messages=messages)

@app.route('/profile')
@login_required
def profile_page():
    return render_template('profile.html', user=current_user)

@app.route('/history')
@login_required
def history_page():
    statement = select(ChatHistory.conversation_id, db.func.max(ChatHistory.timestamp).label('last_message_time')).where(ChatHistory.user_id == current_user.id).group_by(ChatHistory.conversation_id).order_by(db.func.max(ChatHistory.timestamp).desc())
    conversations = db.session.execute(statement).all()
    return render_template('history.html', conversations=conversations, user=current_user)

@app.route('/faq')
@login_required
def faq_page():
    return render_template('faq.html', user=current_user)

@app.route('/login')
def login_page(): return render_template('login.html')

@app.route('/signup')
def signup_page(): return render_template('signup.html')

@app.route('/admin/browse_documents')
@login_required
def browse_documents_page():
    if current_user.email != ADMIN_EMAIL:
        return redirect(url_for('chat_page'))
    return render_template('browse_documents.html', user=current_user)
    
@app.route('/admin/chat')
@login_required
def admin_chat_page():
    if current_user.email != ADMIN_EMAIL:
        return redirect(url_for('chat_page'))
    if 'conversation_id' not in session:
        session['conversation_id'] = str(uuid.uuid4())
    return render_template('admin_chat.html', user=current_user, messages=[])

@app.route('/admin/profile')
@login_required
def admin_profile_page():
    if current_user.email != ADMIN_EMAIL:
        return redirect(url_for('profile_page'))
    return render_template('admin_profile.html', user=current_user)

@app.route('/admin')
@login_required
def admin_page():
    if current_user.email != ADMIN_EMAIL:
        return redirect(url_for('chat_page'))
    return render_template('admin.html', user=current_user)


# --- AUTHENTICATION API ENDPOINTS ---
@app.route('/api/signup', methods=['POST'])
def api_signup():
    data = request.get_json()
    email, phone = data['email'], data['phone_number']
    user_exists = db.session.execute(select(User).where(or_(User.email == email, User.phone_number == phone))).scalar_one_or_none()
    if user_exists: return jsonify({"error": "Email or phone number already exists"}), 409
    hashed_password = generate_password_hash(data['password'], method='pbkdf2:sha256')
    new_user = User(email=email, phone_number=phone, first_name=data['first_name'], last_name=data['last_name'], password=hashed_password)
    db.session.add(new_user); db.session.commit()
    app.logger.info(f"New user signed up: {email}")
    return jsonify({"message": "Signup successful"}), 201

@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.get_json()
    login_identifier, password = data['login_identifier'], data['password']
    statement = select(User).where(or_(User.email == login_identifier, User.phone_number == login_identifier))
    user = db.session.execute(statement).scalar_one_or_none()
    if not user or not check_password_hash(user.password, password):
        return jsonify({"error": "Invalid credentials"}), 401
    login_user(user)
    session['conversation_id'] = str(uuid.uuid4())
    if user.email == ADMIN_EMAIL: return jsonify({"redirect": url_for('admin_page')})
    return jsonify({"redirect": url_for('chat_page')})

@app.route('/api/logout', methods=['POST'])
@login_required
def api_logout():
    logout_user()
    return jsonify({"redirect": url_for('login_page')})


# --- FEATURE API ENDPOINTS ---
@app.route('/api/new_chat', methods=['POST'])
@login_required
def new_chat():
    session['conversation_id'] = str(uuid.uuid4())
    session.pop('chat_doc_id', None) 
    return jsonify({"message": "New chat started"})

@app.route('/api/conversation/<conversation_id>', methods=['GET'])
@login_required
def get_conversation(conversation_id):
    statement = select(ChatHistory).where(ChatHistory.user_id == current_user.id, ChatHistory.conversation_id == conversation_id).order_by(ChatHistory.timestamp.asc())
    messages = db.session.execute(statement).scalars().all()
    session['conversation_id'] = conversation_id
    return jsonify([{"query": msg.query, "response": msg.response} for msg in messages])

@app.route('/api/upload', methods=['POST'])
@login_required
def api_upload():
    if 'file' not in request.files: return jsonify({"error": "No file part"}), 400
    file = request.files['file']
    if file.filename == '': return jsonify({"error": "No selected file"}), 400
    try:
        user_collection_name = f"user_{current_user.id}_temp"
        _, ext = os.path.splitext(file.filename)
        temp_filepath = os.path.join(ADMIN_DOCS_FOLDER, f"temp_{current_user.id}{ext}")
        file.save(temp_filepath)
        text = extract_text_from_file(temp_filepath, ext)
        os.remove(temp_filepath)
        if not text: return jsonify({"error": "Could not read file"}), 500
        chunks = [text[i:i+1000] for i in range(0, len(text), 800)]
        collection = chroma_client.get_or_create_collection(name=user_collection_name)
        existing = collection.get()
        if existing['ids']: collection.delete(ids=existing['ids'])
        collection.add(ids=[f"chunk_{i}" for i in range(len(chunks))], documents=chunks)
        return jsonify({"message": f"'{file.filename}' is ready."}), 200
    except Exception as e:
        app.logger.error(f"File upload failed for {current_user.email}: {e}")
        return jsonify({"error": "File processing failed."}), 500

@app.route('/api/chat', methods=['POST'])
@login_required
def api_chat():
    data = request.get_json()
    user_query = data.get("query")
    doc_id = data.get("doc_id")
    conv_id = session.get('conversation_id', str(uuid.uuid4()))
    session['conversation_id'] = conv_id
    
    try:
        lang = detect(user_query)
    except:
        lang = 'en'
    
    if doc_id and session.get('pending_doc_web_search') and user_query.lower().strip() in ['yes', 'y', 'ok', 'sure']:
        web_query = session.pop('pending_doc_web_search', None)
        app.logger.info(f"Admin consented to web search for: '{web_query}'")
        system_prompt = "You are a helpful AI assistant. Be precise and concise."
        final_answer = call_openai_api(system_prompt, web_query, lang=lang)
        
        new_chat = ChatHistory(user_id=current_user.id, conversation_id=conv_id, query=user_query, response=final_answer)
        db.session.add(new_chat); db.session.commit()
        return jsonify({"answer": final_answer, "chat_id": new_chat.id})

    session.pop('pending_doc_web_search', None)
    
    query_embedding = embedding_model.encode(user_query).tolist()
    
    if doc_id:
        app.logger.info(f"Performing SCOPED search on doc_id: {doc_id} for query: '{user_query}'")
        search_filter = {"document_id": str(doc_id)}
        admin_results = admin_collection.query(query_embeddings=[query_embedding], n_results=5, where=search_filter)
        context = "\n\n".join(admin_results['documents'][0]) if admin_results.get('documents') and admin_results['documents'][0] else ""
        if not context.strip():
            app.logger.info(f"No context found for doc_id {doc_id}. Asking for web search permission.")
            session['pending_doc_web_search'] = user_query
            final_answer = "I could not find an answer in the selected document. Would you like me to perform a web search?"
        else:
            system_prompt = "You are a specialized AI assistant. Your ONLY task is to answer the user's question based strictly on the provided document context. Do not use any external knowledge. If the answer is not in the context, you MUST say 'I cannot find an answer to that in the provided document.'"
            user_prompt = f"Document Context:\n---\n{context}\n---\n\nQuestion: {user_query}"
            final_answer = call_openai_api(system_prompt, user_prompt, lang=lang)
    else:
        statement = select(ChatHistory).where(ChatHistory.conversation_id == conv_id).order_by(ChatHistory.timestamp.desc()).limit(4)
        history = db.session.execute(statement).scalars().all()
        history.reverse()
        memory = "\n".join([f"Human: {h.query}\nAI: {h.response}" for h in history])
        admin_results = admin_collection.query(query_embeddings=[query_embedding], n_results=3)
        admin_context = "\n\n".join(admin_results['documents'][0]) if admin_results.get('documents') and admin_results['documents'][0] else ""
        user_context = ""
        try:
            user_collection = chroma_client.get_collection(name=f"user_{current_user.id}_temp")
            user_context = "\n\n".join(user_collection.query(query_embeddings=[query_embedding], n_results=2)['documents'][0])
        except Exception: pass
        
        full_context = f"{admin_context}\n\n{user_context}".strip()
        
        if full_context:
            app.logger.info("Context found in documents. Answering from document first.")
            system_prompt = f"You are an AI assistant for IMT Ghaziabad. Recent conversation history:\n{memory}\n\nFirst, try to answer the user's question based ONLY on the provided context from the documents. If the answer is not in the context, then use your general knowledge to answer."
            user_prompt = f"Official Document Context:\n---\n{admin_context}\n---\n\nUser's Personal Document Context:\n---\n{user_context}\n---\n\nQuestion: {user_query}"
            final_answer = call_openai_api(system_prompt, user_prompt, lang=lang)
        else:
            app.logger.info("No relevant context found. Answering from general knowledge (web search).")
            system_prompt = f"You are a helpful AI assistant for IMT Ghaziabad. Recent conversation history:\n{memory}\n\nAnswer the user's question using your general knowledge."
            user_prompt = user_query
            final_answer = call_openai_api(system_prompt, user_prompt, lang=lang)

    new_chat = ChatHistory(user_id=current_user.id, conversation_id=conv_id, query=user_query, response=final_answer)
    db.session.add(new_chat); db.session.commit()
    return jsonify({"answer": final_answer, "chat_id": new_chat.id})

@app.route('/api/chat/rate', methods=['POST'])
@login_required
def rate_chat_message():
    data = request.get_json()
    chat_id, rating = data.get('chat_id'), data.get('rating')
    message = db.session.get(ChatHistory, chat_id)
    if message and message.user_id == current_user.id:
        message.rating = rating
        db.session.commit()
        return jsonify({"message": "Feedback received."})
    return jsonify({"error": "Message not found or unauthorized."}), 404

@app.route('/api/faq/trending', methods=['GET'])
@login_required
def get_trending_questions():
    try:
        seven_days_ago = datetime.utcnow() - timedelta(days=7)
        excluded = ['yes', 'y', 'ok', 'sure', 'no', 'thanks', 'thank you']
        statement = select(ChatHistory.query, db.func.count(ChatHistory.query).label('query_count')).where(ChatHistory.timestamp > seven_days_ago, db.func.length(ChatHistory.query) > 15, ChatHistory.query.notin_(excluded)).group_by(ChatHistory.query).order_by(db.func.count(ChatHistory.query).desc()).limit(5)
        results = db.session.execute(statement).all()
        return jsonify([{"question": row.query} for row in results])
    except Exception as e:
        app.logger.error(f"Error fetching trending questions: {e}", exc_info=True)
        return jsonify({"error": "Failed to load trending questions."}), 500

@app.route('/api/profile/update', methods=['POST'])
@login_required
def update_profile():
    data = request.get_json()
    user = db.session.get(User, current_user.id)
    if 'new_password' in data and data['new_password']:
        if check_password_hash(user.password, data['current_password']):
            user.password = generate_password_hash(data['new_password'], method='pbkdf2:sha256')
            db.session.commit()
            return jsonify({"message": "Password updated."})
        else: return jsonify({"error": "Incorrect current password."}), 400
    return jsonify({"error": "No update performed."}), 400

@app.route('/api/profile/upload_picture', methods=['POST'])
@login_required
def upload_picture():
    file = request.files.get('profile_picture')
    if not file: return jsonify({"error": "No file uploaded."}), 400
    filename = secure_filename(f"{current_user.id}_{file.filename}")
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    Image.open(file.stream).thumbnail((300, 300)).save(filepath)
    user = db.session.get(User, current_user.id)
    user.profile_picture = filename
    db.session.commit()
    return jsonify({"message": "Picture updated.", "filepath": f"/static/uploads/profiles/{filename}"})

@app.route('/api/admin/upload_doc', methods=['POST'])
@login_required
def admin_upload_doc():
    if current_user.email != ADMIN_EMAIL: return jsonify({"error": "Unauthorized"}), 403
    file = request.files.get('file')
    category = request.form.get('category')
    if not file or not category: return jsonify({"error": "Missing file or category"}), 400
    try:
        filename = secure_filename(file.filename)
        filepath = os.path.join(ADMIN_DOCS_FOLDER, filename)
        file.save(filepath)
        new_doc = AdminDocument(file_name=filename, category=category)
        db.session.add(new_doc); db.session.commit()
        _, ext = os.path.splitext(filename)
        text = extract_text_from_file(filepath, ext)
        if not text: return jsonify({"error": "Could not read file"}), 500
        chunks = [text[i:i+1000] for i in range(0, len(text), 800)]
        ids = [f"doc_{new_doc.id}_chunk_{i}" for i in range(len(chunks))]
        metadatas = [{"document_id": str(new_doc.id)} for _ in chunks]
        admin_collection.add(ids=ids, metadatas=metadatas, documents=chunks)
        faq_prompt = f"Analyze text. Generate 5 relevant Q&A pairs. Answers MUST be from text. Return ONLY a valid JSON array of objects with 'question' and 'answer' keys.\n\nText:\n{text[:4000]}"
        faq_response_str = call_openai_api("You are a system that only outputs raw JSON.", faq_prompt)
        try:
            json_start = faq_response_str.find('[')
            json_end = faq_response_str.rfind(']')
            if json_start != -1 and json_end != -1:
                clean_json_str = faq_response_str[json_start:json_end+1]
                faq_list = json.loads(clean_json_str)
                db.session.execute(db.delete(FAQ).where(FAQ.document_id == new_doc.id))
                for qa in faq_list:
                    if isinstance(qa, dict) and qa.get('question') and qa.get('answer'):
                        db.session.add(FAQ(document_id=new_doc.id, question=qa['question'], answer=qa['answer']))
                db.session.commit()
            else: raise ValueError("No JSON array in response.")
        except Exception as e: app.logger.error(f"Could not parse FAQ JSON: {faq_response_str}. Error: {e}")
        return jsonify({"message": f"'{filename}' processed."}), 200
    except Exception as e:
        db.session.rollback()
        app.logger.error(f"Admin doc upload failed: {e}")
        return jsonify({"error": "An error occurred"}), 500

@app.route('/api/admin/data', methods=['GET'])
@login_required
def admin_data():
    if current_user.email != ADMIN_EMAIL: return jsonify({"error": "Unauthorized"}), 403
    total_users = db.session.execute(select(db.func.count(User.id))).scalar()
    twenty_four_hours_ago = datetime.utcnow() - timedelta(hours=24)
    active_user_ids = db.session.execute(select(ChatHistory.user_id).where(ChatHistory.timestamp > twenty_four_hours_ago).distinct()).all()
    queries_per_day = db.session.execute(select(db.func.date(ChatHistory.timestamp), db.func.count(ChatHistory.id)).group_by(db.func.date(ChatHistory.timestamp)).order_by(db.func.date(ChatHistory.timestamp).desc()).limit(7)).all()
    analytics_data = [{"date": str(d), "count": c} for d, c in reversed(queries_per_day)]
    recent_users_result = db.session.execute(select(User).order_by(User.created_at.desc()).limit(10)).scalars().all()
    recent_users_data = [{"email": u.email, "joined": u.created_at.strftime('%Y-%m-%d')} for u in recent_users_result]
    return jsonify({"total_users": total_users, "active_users": len(active_user_ids), "analytics": analytics_data, "recent_users": recent_users_data})

@app.route('/api/docs/get_name/<int:doc_id>', methods=['GET'])
@login_required
def get_doc_name(doc_id):
    if current_user.email != ADMIN_EMAIL: return jsonify({"error": "Unauthorized"}), 403
    doc = db.session.get(AdminDocument, doc_id)
    if doc: return jsonify({"name": doc.file_name})
    return jsonify({"error": "Document not found"}), 404

@app.route('/api/docs/all', methods=['GET'])
@login_required
def get_all_docs():
    if current_user.email != ADMIN_EMAIL: return jsonify({"error": "Unauthorized"}), 403
    docs = db.session.execute(select(AdminDocument).order_by(AdminDocument.file_name)).scalars().all()
    return jsonify([{"id": doc.id, "name": doc.file_name} for doc in docs])

@app.route('/api/docs/categories', methods=['GET'])
@login_required
def get_doc_categories():
    if current_user.email != ADMIN_EMAIL: return jsonify({"error": "Unauthorized"}), 403
    cats = db.session.execute(select(AdminDocument.category).distinct().order_by(AdminDocument.category)).all()
    return jsonify([c[0] for c in cats])

@app.route('/api/docs/by_category/<category>', methods=['GET'])
@login_required
def get_docs_by_category(category):
    if current_user.email != ADMIN_EMAIL: return jsonify({"error": "Unauthorized"}), 403
    docs = db.session.execute(select(AdminDocument).where(AdminDocument.category == category).order_by(AdminDocument.file_name)).scalars().all()
    return jsonify([{"id": doc.id, "name": doc.file_name} for doc in docs])

@app.route('/api/docs/search', methods=['GET'])
@login_required
def search_docs():
    if current_user.email != ADMIN_EMAIL: return jsonify({"error": "Unauthorized"}), 403
    query = request.args.get('q', '')
    if len(query) < 2: return jsonify([])
    search_term = f"%{query}%"
    docs = db.session.execute(select(AdminDocument).where(AdminDocument.file_name.like(search_term)).limit(10)).scalars().all()
    return jsonify([{"id": doc.id, "name": doc.file_name} for doc in docs])

@app.route('/api/faq/categories', methods=['GET'])
@login_required
def get_faq_categories():
    cats = db.session.execute(select(AdminDocument.category).distinct()).all()
    return jsonify([c[0] for c in cats])

@app.route('/api/faq/questions/<category>', methods=['GET'])
@login_required
def get_faq_questions(category):
    try:
        docs = db.session.execute(select(AdminDocument).where(AdminDocument.category == category)).scalars().all()
        doc_ids = [d.id for d in docs]
        if not doc_ids: return jsonify([])
        faqs = db.session.execute(select(FAQ).where(FAQ.document_id.in_(doc_ids))).scalars().all()
        return jsonify([{"question": f.question, "answer": f.answer} for f in faqs])
    except Exception as e:
        app.logger.error(f"Error fetching questions for '{category}': {e}", exc_info=True)
        return jsonify({"error": "Failed to load questions."}), 500

@app.route('/api/faq_chat', methods=['POST'])
@login_required
def api_faq_chat():
    query = request.json.get("query")
    if session.get('pending_web_search') and query.lower().strip() in ['yes', 'y', 'ok']:
        web_query = session.pop('pending_web_search', None)
        answer = call_openai_api("You are a helpful AI assistant.", web_query)
        return jsonify({"answer": answer})
    session.pop('pending_web_search', None)
    embedding = embedding_model.encode(query).tolist()
    results = admin_collection.query(query_embeddings=[embedding], n_results=3)
    context = "\n\n".join(results['documents'][0])
    if context:
        prompt = f"Context:\n{context}\n\nQuestion: {query}"
        answer = call_openai_api("Answer based ONLY on the context.", prompt)
        return jsonify({"answer": answer})
    else:
        session['pending_web_search'] = query
        return jsonify({"answer": "I could not find an answer in the documents. Search the web?"})

@app.route('/api/faq/generate_dynamic', methods=['POST'])
@login_required
def generate_dynamic_faq():
    term = request.json.get("term")
    if not term or len(term) < 3: return jsonify([])
    try:
        embedding = embedding_model.encode(term).tolist()
        results = admin_collection.query(query_embeddings=[embedding], n_results=5)
        context = "\n\n".join(results['documents'][0])
        if not context: return jsonify([])
        prompt = f"Analyze text relevant to '{term}'. Generate 3-5 Q&A pairs. Answers must be from the text. Return ONLY a valid JSON array of objects.\n\nText:\n{context}"
        response_str = call_openai_api("You are a system that only outputs raw JSON.", prompt)
        start, end = response_str.find('['), response_str.rfind(']')
        if start != -1 and end != -1:
            return jsonify(json.loads(response_str[start:end+1]))
        return jsonify([])
    except Exception as e:
        app.logger.error(f"Dynamic FAQ error: {e}")
        return jsonify({"error": "Failed to generate FAQs."}), 500

@app.route('/api/admin/download_doc/<int:doc_id>')
@login_required
def download_doc(doc_id):
    if current_user.email != ADMIN_EMAIL: return "Unauthorized", 403
    doc = db.session.get(AdminDocument, doc_id)
    if not doc: return "File not found.", 404
    return send_from_directory(ADMIN_DOCS_FOLDER, doc.file_name, as_attachment=True)

@app.route('/api/admin/view_doc/<int:doc_id>')
@login_required
def view_doc(doc_id):
    if current_user.email != ADMIN_EMAIL: return "Unauthorized", 403
    doc = db.session.get(AdminDocument, doc_id)
    if not doc: return "File not found.", 404
    return send_from_directory(ADMIN_DOCS_FOLDER, doc.file_name)

@app.route('/api/admin/rename_doc/<int:doc_id>', methods=['POST'])
@login_required
def rename_doc(doc_id):
    if current_user.email != ADMIN_EMAIL: return "Unauthorized", 403
    doc = db.session.get(AdminDocument, doc_id)
    if not doc: return jsonify({"error": "File not found."}), 404
    new_name = request.json.get('new_name')
    if not new_name: return jsonify({"error": "New name is required."}), 400
    try:
        _, old_ext = os.path.splitext(doc.file_name)
        new_name_base, new_ext = os.path.splitext(new_name)
        if new_ext.lower() != old_ext.lower():
            new_name = new_name_base + old_ext
        old_path = os.path.join(ADMIN_DOCS_FOLDER, doc.file_name)
        new_path = os.path.join(ADMIN_DOCS_FOLDER, secure_filename(new_name))
        os.rename(old_path, new_path)
        doc.file_name = secure_filename(new_name)
        db.session.commit()
        return jsonify({"message": "File renamed.", "new_name": doc.file_name})
    except Exception as e:
        app.logger.error(f"Error renaming file: {e}")
        return jsonify({"error": "An error occurred."}), 500

@app.route('/api/admin/delete_doc/<int:doc_id>', methods=['POST'])
@login_required
def delete_doc(doc_id):
    if current_user.email != ADMIN_EMAIL: return jsonify({"error": "Unauthorized"}), 403
    doc = db.session.get(AdminDocument, doc_id)
    if not doc: return jsonify({"error": "File not found."}), 404
    try:
        results = admin_collection.get(where={"document_id": str(doc.id)})
        if results['ids']: admin_collection.delete(ids=results['ids'])
        file_path = os.path.join(ADMIN_DOCS_FOLDER, doc.file_name)
        if os.path.exists(file_path): os.remove(file_path)
        db.session.execute(db.delete(FAQ).where(FAQ.document_id == doc_id))
        db.session.delete(doc)
        db.session.commit()
        return jsonify({"message": f"Successfully deleted '{doc.file_name}'."})
    except Exception as e:
        db.session.rollback()
        app.logger.error(f"Error deleting document {doc_id}: {e}")
        return jsonify({"error": "Error during deletion."}), 500

# --- MAIN EXECUTION ---
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(host='0.0.0.0', port=5001, debug=True)

