# --- Complete app.py with All Features and Final Fixes ---

import os
import logging
import json
import uuid
from flask import Flask, request, jsonify, render_template, redirect, url_for, session, send_from_directory
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from datetime import datetime, timedelta
from sqlalchemy import or_, select
from PIL import Image
from markupsafe import Markup
import markdown
import openai

# Import new modules
from config import Config
from models import db, User, ChatHistory, AdminDocument, FAQ
from security import SecurityValidator, FileValidator
from exceptions import (
    ValidationError, AuthenticationError, AuthorizationError,
    FileProcessingError, DatabaseError, ExternalServiceError, ResourceNotFoundError
)
from middleware import admin_required, rate_limit, validate_json_request, error_handler
from database import setup_database_engine
from utils import extract_text_from_file, chunk_text, cleanup_temp_file, ensure_directory_exists

# Document processing libraries
from sentence_transformers import SentenceTransformer
import chromadb
from langdetect import detect

app = Flask(__name__, template_folder='templates', static_folder='static')
CORS(app, origins=Config.CORS_ORIGINS)

# --- REGISTER THE MARKDOWN FILTER ---
@app.template_filter('markdown')
def markdown_filter(text):
    return Markup(markdown.markdown(text, extensions=['fenced_code']))

# --- CONFIGURATION ---
# Validate configuration before starting
config_errors = Config.validate()
if config_errors:
    for error in config_errors:
        print(f"Configuration Error: {error}")
    raise RuntimeError("Invalid configuration. Please check your .env file.")

app.config['SECRET_KEY'] = Config.SECRET_KEY
app.config['SQLALCHEMY_DATABASE_URI'] = Config.get_database_uri()
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = Config.SQLALCHEMY_TRACK_MODIFICATIONS
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = Config.SQLALCHEMY_ENGINE_OPTIONS
app.config['MAX_CONTENT_LENGTH'] = Config.MAX_CONTENT_LENGTH
app.config['SESSION_COOKIE_SECURE'] = Config.SESSION_COOKIE_SECURE
app.config['SESSION_COOKIE_HTTPONLY'] = Config.SESSION_COOKIE_HTTPONLY
app.config['SESSION_COOKIE_SAMESITE'] = Config.SESSION_COOKIE_SAMESITE
app.config['PERMANENT_SESSION_LIFETIME'] = Config.PERMANENT_SESSION_LIFETIME
app.config['ADMIN_EMAIL'] = Config.ADMIN_EMAIL

BASE_DIR = Config.get_base_dir()
PROFILE_UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static/uploads/profiles')
ADMIN_DOCS_FOLDER = os.path.join(BASE_DIR, 'admin_documents')
CHROMA_PERSIST_DIR = os.path.join(BASE_DIR, 'chroma_db')

app.config['UPLOAD_FOLDER'] = PROFILE_UPLOAD_FOLDER

# Create necessary directories
ensure_directory_exists(PROFILE_UPLOAD_FOLDER)
ensure_directory_exists(ADMIN_DOCS_FOLDER)

# --- LOGGING SETUP ---
logging.basicConfig(
    filename=Config.LOG_FILE,
    level=getattr(logging, Config.LOG_LEVEL),
    format='%(asctime)s %(levelname)s [%(name)s] %(message)s'
)
logger = logging.getLogger(__name__)

# --- DATABASE & LOGIN MANAGER INITIALIZATION ---
db.init_app(app)
setup_database_engine(app, db)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login_page'

@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except Exception as e:
        logger.error(f"Error loading user {user_id}: {e}")
        return None

# --- AI & VECTOR DB SETUP ---
try:
    logger.info("Loading local embedding model...")
    embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
    logger.info("Model loaded successfully.")
except Exception as e:
    logger.error(f"Failed to load embedding model: {e}")
    raise RuntimeError("Failed to initialize AI model")

try:
    chroma_client = chromadb.PersistentClient(path=CHROMA_PERSIST_DIR)
    admin_collection = chroma_client.get_or_create_collection(name="imt_ghaziabad_knowledge_base")
except Exception as e:
    logger.error(f"Failed to initialize vector database: {e}")
    raise RuntimeError("Failed to initialize vector database")


# --- HELPER FUNCTIONS ---
def call_openai_api(system_prompt: str, user_prompt: str, lang: str = 'en') -> str:
    """Call OpenAI API with error handling."""
    api_key = Config.OPENAI_API_KEY
    if not api_key:
        logger.error("OpenAI API key not configured")
        raise ExternalServiceError("AI service not configured")
    
    try:
        client = openai.OpenAI(api_key=api_key)
        lang_instruction = f"Your response MUST be in the same language as the user's question, which is likely {lang}."
        full_system_prompt = f"{system_prompt}\n{lang_instruction}"
        
        response = client.chat.completions.create(
            model="gpt-4-turbo",
            messages=[
                {"role": "system", "content": full_system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            timeout=30
        )
        return response.choices[0].message.content
    except Exception as e:
        logger.error(f"OpenAI API error: {e}")
        raise ExternalServiceError("AI service temporarily unavailable")


# --- ERROR HANDLERS ---
@app.errorhandler(ValidationError)
def handle_validation_error(error):
    logger.warning(f"Validation error: {error.message}")
    return jsonify({"error": error.message}), error.status_code

@app.errorhandler(AuthenticationError)
def handle_authentication_error(error):
    logger.warning(f"Authentication error: {error.message}")
    return jsonify({"error": error.message}), error.status_code

@app.errorhandler(AuthorizationError)
def handle_authorization_error(error):
    logger.warning(f"Authorization error: {error.message}")
    return jsonify({"error": error.message}), error.status_code

@app.errorhandler(ResourceNotFoundError)
def handle_resource_not_found_error(error):
    logger.warning(f"Resource not found: {error.message}")
    return jsonify({"error": error.message}), error.status_code

@app.errorhandler(FileProcessingError)
def handle_file_processing_error(error):
    logger.error(f"File processing error: {error.message}")
    return jsonify({"error": error.message}), error.status_code

@app.errorhandler(DatabaseError)
def handle_database_error(error):
    logger.error(f"Database error: {error.message}")
    return jsonify({"error": "Database operation failed"}), error.status_code

@app.errorhandler(ExternalServiceError)
def handle_external_service_error(error):
    logger.error(f"External service error: {error.message}")
    return jsonify({"error": error.message}), error.status_code

@app.errorhandler(413)
def handle_file_too_large(error):
    logger.warning("File too large upload attempt")
    return jsonify({"error": "File size exceeds maximum allowed size"}), 413

@app.errorhandler(500)
def handle_internal_error(error):
    logger.error(f"Internal server error: {error}", exc_info=True)
    return jsonify({"error": "An internal error occurred"}), 500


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
    if current_user.email != Config.ADMIN_EMAIL:
        return redirect(url_for('chat_page'))
    return render_template('browse_documents.html', user=current_user)
    
@app.route('/admin/chat')
@login_required
def admin_chat_page():
    if current_user.email != Config.ADMIN_EMAIL:
        return redirect(url_for('chat_page'))
    if 'conversation_id' not in session:
        session['conversation_id'] = str(uuid.uuid4())
    return render_template('admin_chat.html', user=current_user, messages=[])

@app.route('/admin/profile')
@login_required
def admin_profile_page():
    if current_user.email != Config.ADMIN_EMAIL:
        return redirect(url_for('profile_page'))
    return render_template('admin_profile.html', user=current_user)

@app.route('/admin')
@login_required
def admin_page():
    if current_user.email != Config.ADMIN_EMAIL:
        return redirect(url_for('chat_page'))
    return render_template('admin.html', user=current_user)


# --- AUTHENTICATION API ENDPOINTS ---
@app.route('/api/signup', methods=['POST'])
@error_handler
@rate_limit(max_requests=5, window_seconds=300)  # 5 signups per 5 minutes
@validate_json_request(required_fields=['email', 'phone_number', 'password', 'first_name', 'last_name'])
def api_signup():
    """User signup with validation."""
    data = request.get_json()
    
    # Validate inputs
    email = data['email'].strip().lower()
    if not SecurityValidator.validate_email(email):
        raise ValidationError("Invalid email format")
    
    phone = data['phone_number'].strip()
    if not SecurityValidator.validate_phone(phone):
        raise ValidationError("Invalid phone number format")
    
    password = data['password']
    is_valid, error_msg = SecurityValidator.validate_password(password)
    if not is_valid:
        raise ValidationError(error_msg)
    
    # Validate names
    SecurityValidator.validate_name(data['first_name'].strip(), "First name")
    SecurityValidator.validate_name(data['last_name'].strip(), "Last name")
    
    try:
        # Check if user already exists
        statement = select(User).where(or_(User.email == email, User.phone_number == phone))
        user_exists = db.session.execute(statement).scalar_one_or_none()
        
        if user_exists:
            raise ValidationError("Email or phone number already exists")
        
        # Create new user
        hashed_password = generate_password_hash(password, method='pbkdf2:sha256')
        new_user = User(
            email=email,
            phone_number=phone,
            first_name=data['first_name'].strip(),
            last_name=data['last_name'].strip(),
            password=hashed_password
        )
        
        db.session.add(new_user)
        db.session.commit()
        
        logger.info(f"New user signed up: {email}")
        return jsonify({"message": "Signup successful"}), 201
    
    except ValidationError:
        raise
    except Exception as e:
        db.session.rollback()
        logger.error(f"Signup error: {e}")
        raise DatabaseError("Failed to create user account")

@app.route('/api/login', methods=['POST'])
@error_handler
@rate_limit(max_requests=10, window_seconds=300)  # 10 login attempts per 5 minutes
@validate_json_request(required_fields=['login_identifier', 'password'])
def api_login():
    """User login with security checks."""
    data = request.get_json()
    login_identifier = SecurityValidator.sanitize_input(data['login_identifier'].strip().lower())
    password = data['password']
    
    try:
        statement = select(User).where(
            or_(User.email == login_identifier, User.phone_number == login_identifier)
        )
        user = db.session.execute(statement).scalar_one_or_none()
        
        if not user or not check_password_hash(user.password, password):
            logger.warning(f"Failed login attempt for: {login_identifier}")
            raise AuthenticationError("Invalid credentials")
        
        login_user(user)
        session['conversation_id'] = str(uuid.uuid4())
        session.permanent = True
        
        logger.info(f"User logged in: {user.email}")
        
        if user.email == Config.ADMIN_EMAIL:
            return jsonify({"redirect": url_for('admin_page')})
        return jsonify({"redirect": url_for('chat_page')})
    
    except (ValidationError, AuthenticationError):
        raise
    except Exception as e:
        logger.error(f"Login error: {e}")
        raise DatabaseError("Login failed")

@app.route('/api/logout', methods=['POST'])
@login_required
@error_handler
def api_logout():
    """User logout."""
    email = current_user.email
    logout_user()
    session.clear()
    logger.info(f"User logged out: {email}")
    return jsonify({"redirect": url_for('login_page')})


# --- FEATURE API ENDPOINTS ---
@app.route('/api/new_chat', methods=['POST'])
@login_required
@error_handler
def new_chat():
    """Start a new chat conversation."""
    session['conversation_id'] = str(uuid.uuid4())
    session.pop('chat_doc_id', None)
    return jsonify({"message": "New chat started"})

@app.route('/api/conversation/<conversation_id>', methods=['GET'])
@login_required
@error_handler
def get_conversation(conversation_id):
    """Get conversation history."""
    try:
        # Validate conversation_id format
        conversation_id = SecurityValidator.sanitize_input(conversation_id, max_length=36)
        
        statement = select(ChatHistory).where(
            ChatHistory.user_id == current_user.id,
            ChatHistory.conversation_id == conversation_id
        ).order_by(ChatHistory.timestamp.asc())
        
        messages = db.session.execute(statement).scalars().all()
        session['conversation_id'] = conversation_id
        
        return jsonify([
            {"query": msg.query, "response": msg.response}
            for msg in messages
        ])
    except Exception as e:
        logger.error(f"Error fetching conversation: {e}")
        raise DatabaseError("Failed to fetch conversation")

@app.route('/api/conversations', methods=['GET'])
@login_required
@error_handler
def get_conversations():
    """Get all conversations with pagination and search."""
    try:
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        search_query = request.args.get('search', '', type=str).strip()
        
        # Limit per_page to reasonable value
        per_page = min(per_page, 100)
        
        # Base query: get first message of each conversation for preview
        subquery = select(
            ChatHistory.conversation_id,
            db.func.min(ChatHistory.timestamp).label('first_timestamp'),
            db.func.max(ChatHistory.timestamp).label('last_timestamp')
        ).where(
            ChatHistory.user_id == current_user.id
        ).group_by(ChatHistory.conversation_id).subquery()
        
        # Get first messages for titles
        statement = select(ChatHistory).join(
            subquery,
            (ChatHistory.conversation_id == subquery.c.conversation_id) &
            (ChatHistory.timestamp == subquery.c.first_timestamp)
        )
        
        # Add search filter if provided
        if search_query:
            statement = statement.where(
                or_(
                    ChatHistory.query.like(f'%{search_query}%'),
                    ChatHistory.response.like(f'%{search_query}%')
                )
            )
        
        # Order by last message time
        statement = statement.join(
            subquery,
            ChatHistory.conversation_id == subquery.c.conversation_id
        ).order_by(subquery.c.last_timestamp.desc())
        
        # Get total count
        count_statement = select(db.func.count()).select_from(
            select(ChatHistory.conversation_id).where(
                ChatHistory.user_id == current_user.id
            ).group_by(ChatHistory.conversation_id).subquery()
        )
        total = db.session.execute(count_statement).scalar() or 0
        
        # Apply pagination
        offset = (page - 1) * per_page
        statement = statement.offset(offset).limit(per_page)
        
        messages = db.session.execute(statement).scalars().all()
        
        conversations = []
        for msg in messages:
            # Get the last timestamp for this conversation
            last_msg = db.session.execute(
                select(ChatHistory).where(
                    ChatHistory.user_id == current_user.id,
                    ChatHistory.conversation_id == msg.conversation_id
                ).order_by(ChatHistory.timestamp.desc()).limit(1)
            ).scalar_one_or_none()
            
            if last_msg:
                # Create a title from first query (truncate to 50 chars)
                title = msg.query[:50] + '...' if len(msg.query) > 50 else msg.query
                
                conversations.append({
                    'conversation_id': msg.conversation_id,
                    'title': title,
                    'preview': msg.query[:100] + '...' if len(msg.query) > 100 else msg.query,
                    'last_message_time': last_msg.timestamp.isoformat(),
                    'timestamp': last_msg.timestamp.strftime('%Y-%m-%d %H:%M')
                })
        
        return jsonify({
            'conversations': conversations,
            'page': page,
            'per_page': per_page,
            'total': total,
            'total_pages': (total + per_page - 1) // per_page
        })
    except Exception as e:
        logger.error(f"Error fetching conversations: {e}")
        raise DatabaseError("Failed to fetch conversations")

@app.route('/api/conversation/<conversation_id>', methods=['DELETE'])
@login_required
@error_handler
def delete_conversation(conversation_id):
    """Delete a conversation."""
    try:
        # Validate conversation_id format
        conversation_id = SecurityValidator.sanitize_input(conversation_id, max_length=36)
        
        # Delete all messages in the conversation
        deleted = db.session.execute(
            select(ChatHistory).where(
                ChatHistory.user_id == current_user.id,
                ChatHistory.conversation_id == conversation_id
            )
        ).scalars().all()
        
        if not deleted:
            raise ResourceNotFoundError("Conversation not found")
        
        for msg in deleted:
            db.session.delete(msg)
        
        db.session.commit()
        
        # Clear session if this was the active conversation
        if session.get('conversation_id') == conversation_id:
            session.pop('conversation_id', None)
        
        return jsonify({"message": "Conversation deleted successfully"})
    except ResourceNotFoundError as e:
        raise e
    except Exception as e:
        logger.error(f"Error deleting conversation: {e}")
        db.session.rollback()
        raise DatabaseError("Failed to delete conversation")

@app.route('/api/upload', methods=['POST'])
@login_required
@error_handler
@rate_limit(max_requests=10, window_seconds=60)
def api_upload():
    """Handle user file uploads with validation."""
    if 'file' not in request.files:
        raise ValidationError("No file part")
    
    file = request.files['file']
    if not file.filename:
        raise ValidationError("No selected file")
    
    # Validate file
    is_valid, error_msg = FileValidator.validate_upload(
        file, Config.ALLOWED_EXTENSIONS, Config.MAX_CONTENT_LENGTH
    )
    if not is_valid:
        raise ValidationError(error_msg)
    
    temp_filepath = None
    try:
        user_collection_name = f"user_{current_user.id}_temp"
        _, ext = os.path.splitext(file.filename)
        
        # Create safe temporary filepath
        safe_filename = FileValidator.get_safe_filename(f"temp_{uuid.uuid4().hex}{ext}")
        temp_filepath = os.path.join(ADMIN_DOCS_FOLDER, safe_filename)
        
        # Save and process file
        file.save(temp_filepath)
        text = extract_text_from_file(temp_filepath, ext)
        
        if not text:
            raise FileProcessingError("Could not extract text from file")
        
        # Chunk the text
        chunks = chunk_text(text, chunk_size=1000, overlap=200)
        
        # Store in vector database
        collection = chroma_client.get_or_create_collection(name=user_collection_name)
        existing = collection.get()
        if existing['ids']:
            collection.delete(ids=existing['ids'])
        
        collection.add(
            ids=[f"chunk_{i}" for i in range(len(chunks))],
            documents=chunks
        )
        
        logger.info(f"File uploaded successfully by user {current_user.email}: {file.filename}")
        return jsonify({"message": f"'{file.filename}' is ready."}), 200
    
    except (ValidationError, FileProcessingError):
        raise
    except Exception as e:
        logger.error(f"File upload failed for {current_user.email}: {e}")
        raise FileProcessingError("File processing failed")
    finally:
        # Cleanup temporary file
        if temp_filepath:
            cleanup_temp_file(temp_filepath)

@app.route('/api/chat', methods=['POST'])
@login_required
@error_handler
@rate_limit(max_requests=30, window_seconds=60)
@validate_json_request(required_fields=['query'])
def api_chat():
    """Handle chat requests with comprehensive error handling."""
    data = request.get_json()
    user_query = SecurityValidator.sanitize_input(data.get("query"), max_length=5000)
    
    if not user_query or not user_query.strip():
        raise ValidationError("Query cannot be empty")
    
    doc_id = data.get("doc_id")
    conv_id = session.get('conversation_id', str(uuid.uuid4()))
    session['conversation_id'] = conv_id
    
    # Detect language
    try:
        lang = detect(user_query)
    except Exception:
        lang = 'en'
    
    try:
        # Handle web search consent for document mode
        if doc_id and session.get('pending_doc_web_search') and user_query.lower().strip() in ['yes', 'y', 'ok', 'sure']:
            web_query = session.pop('pending_doc_web_search', None)
            logger.info(f"Admin consented to web search for: '{web_query}'")
            system_prompt = "You are a helpful AI assistant. Be precise and concise."
            final_answer = call_openai_api(system_prompt, web_query, lang=lang)
            
            new_chat = ChatHistory(
                user_id=current_user.id,
                conversation_id=conv_id,
                query=user_query,
                response=final_answer
            )
            db.session.add(new_chat)
            db.session.commit()
            return jsonify({"answer": final_answer, "chat_id": new_chat.id})

        session.pop('pending_doc_web_search', None)
        
        # Generate query embedding
        query_embedding = embedding_model.encode(user_query).tolist()
        
        # Document-scoped search
        if doc_id:
            logger.info(f"Performing SCOPED search on doc_id: {doc_id} for query: '{user_query}'")
            search_filter = {"document_id": str(doc_id)}
            admin_results = admin_collection.query(
                query_embeddings=[query_embedding],
                n_results=5,
                where=search_filter
            )
            context = "\n\n".join(admin_results['documents'][0]) if admin_results.get('documents') and admin_results['documents'][0] else ""
            
            if not context.strip():
                logger.info(f"No context found for doc_id {doc_id}. Asking for web search permission.")
                session['pending_doc_web_search'] = user_query
                final_answer = "I could not find an answer in the selected document. Would you like me to perform a web search?"
            else:
                system_prompt = "You are a specialized AI assistant. Your ONLY task is to answer the user's question based strictly on the provided document context. Do not use any external knowledge. If the answer is not in the context, you MUST say 'I cannot find an answer to that in the provided document.'"
                user_prompt = f"Document Context:\n---\n{context}\n---\n\nQuestion: {user_query}"
                final_answer = call_openai_api(system_prompt, user_prompt, lang=lang)
        
        # General search with context
        else:
            # Get conversation history
            statement = select(ChatHistory).where(
                ChatHistory.conversation_id == conv_id
            ).order_by(ChatHistory.timestamp.desc()).limit(4)
            history = db.session.execute(statement).scalars().all()
            history.reverse()
            memory = "\n".join([f"Human: {h.query}\nAI: {h.response}" for h in history])
            
            # Search admin documents
            admin_results = admin_collection.query(
                query_embeddings=[query_embedding],
                n_results=3
            )
            admin_context = "\n\n".join(admin_results['documents'][0]) if admin_results.get('documents') and admin_results['documents'][0] else ""
            
            # Search user documents
            user_context = ""
            try:
                user_collection = chroma_client.get_collection(name=f"user_{current_user.id}_temp")
                user_results = user_collection.query(
                    query_embeddings=[query_embedding],
                    n_results=2
                )
                user_context = "\n\n".join(user_results['documents'][0]) if user_results.get('documents') and user_results['documents'][0] else ""
            except Exception:
                pass
            
            full_context = f"{admin_context}\n\n{user_context}".strip()
            
            if full_context:
                logger.info("Context found in documents. Answering from document first.")
                system_prompt = f"You are an AI assistant for IMT Ghaziabad. Recent conversation history:\n{memory}\n\nFirst, try to answer the user's question based ONLY on the provided context from the documents. If the answer is not in the context, then use your general knowledge to answer."
                user_prompt = f"Official Document Context:\n---\n{admin_context}\n---\n\nUser's Personal Document Context:\n---\n{user_context}\n---\n\nQuestion: {user_query}"
                final_answer = call_openai_api(system_prompt, user_prompt, lang=lang)
            else:
                logger.info("No relevant context found. Answering from general knowledge.")
                system_prompt = f"You are a helpful AI assistant for IMT Ghaziabad. Recent conversation history:\n{memory}\n\nAnswer the user's question using your general knowledge."
                user_prompt = user_query
                final_answer = call_openai_api(system_prompt, user_prompt, lang=lang)

        # Save chat history
        new_chat = ChatHistory(
            user_id=current_user.id,
            conversation_id=conv_id,
            query=user_query,
            response=final_answer
        )
        db.session.add(new_chat)
        db.session.commit()
        
        logger.info(f"Chat processed successfully for user {current_user.email}")
        return jsonify({"answer": final_answer, "chat_id": new_chat.id})
    
    except (ValidationError, ExternalServiceError):
        raise
    except Exception as e:
        db.session.rollback()
        logger.error(f"Chat processing error: {e}", exc_info=True)
        raise DatabaseError("Failed to process chat request")

@app.route('/api/chat/rate', methods=['POST'])
@login_required
@error_handler
@validate_json_request(required_fields=['chat_id', 'rating'])
def rate_chat_message():
    """Rate a chat message."""
    try:
        data = request.get_json()
        chat_id = data.get('chat_id')
        rating = data.get('rating')
        
        # Validate rating
        if rating not in [-1, 0, 1]:
            raise ValidationError("Invalid rating value")
        
        message = db.session.get(ChatHistory, chat_id)
        if not message:
            raise ResourceNotFoundError("Message not found")
        
        if message.user_id != current_user.id:
            raise AuthorizationError("Unauthorized to rate this message")
        
        message.rating = rating
        db.session.commit()
        
        logger.info(f"Message {chat_id} rated: {rating}")
        return jsonify({"message": "Feedback received."})
    
    except (ValidationError, ResourceNotFoundError, AuthorizationError):
        raise
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error rating message: {e}")
        raise DatabaseError("Failed to save feedback")

@app.route('/api/faq/trending', methods=['GET'])
@login_required
@error_handler
def get_trending_questions():
    """Get trending questions from the last 7 days."""
    try:
        seven_days_ago = datetime.utcnow() - timedelta(days=7)
        excluded = ['yes', 'y', 'ok', 'sure', 'no', 'thanks', 'thank you']
        
        statement = select(
            ChatHistory.query,
            db.func.count(ChatHistory.query).label('query_count')
        ).where(
            ChatHistory.timestamp > seven_days_ago,
            db.func.length(ChatHistory.query) > 15,
            ChatHistory.query.notin_(excluded)
        ).group_by(ChatHistory.query).order_by(
            db.func.count(ChatHistory.query).desc()
        ).limit(5)
        
        results = db.session.execute(statement).all()
        return jsonify([{"question": row.query} for row in results])
    
    except Exception as e:
        logger.error(f"Error fetching trending questions: {e}")
        raise DatabaseError("Failed to load trending questions")

@app.route('/api/profile/update', methods=['POST'])
@login_required
@error_handler
@validate_json_request(required_fields=['current_password', 'new_password'])
def update_profile():
    """Update user profile (password change)."""
    try:
        data = request.get_json()
        
        if not data.get('new_password'):
            raise ValidationError("New password is required")
        
        # Validate new password
        is_valid, error_msg = SecurityValidator.validate_password(data['new_password'])
        if not is_valid:
            raise ValidationError(error_msg)
        
        user = db.session.get(User, current_user.id)
        
        if not check_password_hash(user.password, data['current_password']):
            raise ValidationError("Incorrect current password")
        
        user.password = generate_password_hash(
            data['new_password'],
            method='pbkdf2:sha256'
        )
        db.session.commit()
        
        logger.info(f"Password updated for user {current_user.email}")
        return jsonify({"message": "Password updated."})
    
    except ValidationError:
        raise
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error updating profile: {e}")
        raise DatabaseError("Failed to update profile")

@app.route('/api/profile/upload_picture', methods=['POST'])
@login_required
@error_handler
def upload_picture():
    """Upload profile picture with validation."""
    file = request.files.get('profile_picture')
    if not file:
        raise ValidationError("No file uploaded")
    
    # Validate file
    is_valid, error_msg = FileValidator.validate_upload(
        file, Config.PROFILE_ALLOWED_EXTENSIONS, 5 * 1024 * 1024  # 5MB max
    )
    if not is_valid:
        raise ValidationError(error_msg)
    
    try:
        filename = FileValidator.get_safe_filename(file.filename, current_user.id)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        
        # Process and save image
        img = Image.open(file.stream)
        img.thumbnail((300, 300))
        img.save(filepath)
        
        user = db.session.get(User, current_user.id)
        user.profile_picture = filename
        db.session.commit()
        
        logger.info(f"Profile picture updated for user {current_user.email}")
        return jsonify({
            "message": "Picture updated.",
            "filepath": f"/static/uploads/profiles/{filename}"
        })
    except Exception as e:
        db.session.rollback()
        logger.error(f"Profile picture upload failed: {e}")
        raise FileProcessingError("Failed to update profile picture")

@app.route('/api/admin/upload_doc', methods=['POST'])
@login_required
@admin_required
@error_handler
@rate_limit(max_requests=20, window_seconds=300)
def admin_upload_doc():
    """Admin document upload with validation and FAQ generation."""
    file = request.files.get('file')
    category = request.form.get('category')
    
    if not file:
        raise ValidationError("Missing file")
    if not category or not category.strip():
        raise ValidationError("Missing category")
    
    # Validate category input
    category = SecurityValidator.sanitize_input(category, max_length=100)
    
    # Validate file
    is_valid, error_msg = FileValidator.validate_upload(
        file, Config.ALLOWED_EXTENSIONS, Config.MAX_CONTENT_LENGTH
    )
    if not is_valid:
        raise ValidationError(error_msg)
    
    try:
        # Save file securely
        filename = FileValidator.get_safe_filename(file.filename)
        filepath = os.path.join(ADMIN_DOCS_FOLDER, filename)
        file.save(filepath)
        
        # Create database record
        new_doc = AdminDocument(file_name=filename, category=category)
        db.session.add(new_doc)
        db.session.commit()
        
        # Extract and process text
        _, ext = os.path.splitext(filename)
        text = extract_text_from_file(filepath, ext)
        
        if not text:
            raise FileProcessingError("Could not extract text from file")
        
        # Chunk and store in vector database
        chunks = chunk_text(text, chunk_size=1000, overlap=200)
        ids = [f"doc_{new_doc.id}_chunk_{i}" for i in range(len(chunks))]
        metadatas = [{"document_id": str(new_doc.id)} for _ in chunks]
        admin_collection.add(ids=ids, metadatas=metadatas, documents=chunks)
        
        # Generate FAQs
        try:
            faq_prompt = f"Analyze the following text and generate 5 relevant question-answer pairs. Answers MUST be based strictly on the text provided. Return ONLY a valid JSON array of objects with 'question' and 'answer' keys.\n\nText:\n{text[:4000]}"
            faq_response_str = call_openai_api(
                "You are a system that only outputs raw JSON.",
                faq_prompt
            )
            
            # Parse FAQ response
            json_start = faq_response_str.find('[')
            json_end = faq_response_str.rfind(']')
            
            if json_start != -1 and json_end != -1:
                clean_json_str = faq_response_str[json_start:json_end+1]
                faq_list = json.loads(clean_json_str)
                
                # Delete existing FAQs for this document
                db.session.execute(db.delete(FAQ).where(FAQ.document_id == new_doc.id))
                
                # Add new FAQs
                for qa in faq_list:
                    if isinstance(qa, dict) and qa.get('question') and qa.get('answer'):
                        db.session.add(FAQ(
                            document_id=new_doc.id,
                            question=qa['question'],
                            answer=qa['answer']
                        ))
                db.session.commit()
            else:
                logger.warning("FAQ generation returned invalid JSON format")
        except Exception as e:
            logger.error(f"FAQ generation failed: {e}")
            # Continue even if FAQ generation fails
        
        logger.info(f"Admin document uploaded: {filename} by {current_user.email}")
        return jsonify({"message": f"'{filename}' processed successfully."}), 200
    
    except (ValidationError, FileProcessingError):
        raise
    except Exception as e:
        db.session.rollback()
        logger.error(f"Admin doc upload failed: {e}")
        raise DatabaseError("Failed to upload document")

@app.route('/api/admin/data', methods=['GET'])
@login_required
@admin_required
@error_handler
def admin_data():
    """Get admin dashboard data."""
    try:
        total_users = db.session.execute(select(db.func.count(User.id))).scalar()
        
        twenty_four_hours_ago = datetime.utcnow() - timedelta(hours=24)
        active_user_ids = db.session.execute(
            select(ChatHistory.user_id)
            .where(ChatHistory.timestamp > twenty_four_hours_ago)
            .distinct()
        ).all()
        
        queries_per_day = db.session.execute(
            select(db.func.date(ChatHistory.timestamp), db.func.count(ChatHistory.id))
            .group_by(db.func.date(ChatHistory.timestamp))
            .order_by(db.func.date(ChatHistory.timestamp).desc())
            .limit(7)
        ).all()
        
        analytics_data = [{"date": str(d), "count": c} for d, c in reversed(queries_per_day)]
        
        recent_users_result = db.session.execute(
            select(User).order_by(User.created_at.desc()).limit(10)
        ).scalars().all()
        
        recent_users_data = [
            {"email": u.email, "joined": u.created_at.strftime('%Y-%m-%d')}
            for u in recent_users_result
        ]
        
        return jsonify({
            "total_users": total_users,
            "active_users": len(active_user_ids),
            "analytics": analytics_data,
            "recent_users": recent_users_data
        })
    except Exception as e:
        logger.error(f"Failed to fetch admin data: {e}")
        raise DatabaseError("Failed to fetch dashboard data")

@app.route('/api/docs/get_name/<int:doc_id>', methods=['GET'])
@login_required
@admin_required
@error_handler
def get_doc_name(doc_id):
    """Get document name by ID."""
    try:
        doc = db.session.get(AdminDocument, doc_id)
        if doc:
            return jsonify({"name": doc.file_name})
        raise ResourceNotFoundError("Document not found")
    except ResourceNotFoundError:
        raise
    except Exception as e:
        logger.error(f"Error fetching document name: {e}")
        raise DatabaseError("Failed to fetch document")

@app.route('/api/docs/all', methods=['GET'])
@login_required
@admin_required
@error_handler
def get_all_docs():
    """Get all documents."""
    try:
        docs = db.session.execute(
            select(AdminDocument).order_by(AdminDocument.file_name)
        ).scalars().all()
        return jsonify([{"id": doc.id, "name": doc.file_name} for doc in docs])
    except Exception as e:
        logger.error(f"Error fetching all documents: {e}")
        raise DatabaseError("Failed to fetch documents")

@app.route('/api/docs/categories', methods=['GET'])
@login_required
@admin_required
@error_handler
def get_doc_categories():
    """Get all document categories."""
    try:
        cats = db.session.execute(
            select(AdminDocument.category).distinct().order_by(AdminDocument.category)
        ).all()
        return jsonify([c[0] for c in cats])
    except Exception as e:
        logger.error(f"Error fetching categories: {e}")
        raise DatabaseError("Failed to fetch categories")

@app.route('/api/docs/by_category/<category>', methods=['GET'])
@login_required
@admin_required
@error_handler
def get_docs_by_category(category):
    """Get documents by category."""
    try:
        category = SecurityValidator.sanitize_input(category, max_length=100)
        docs = db.session.execute(
            select(AdminDocument)
            .where(AdminDocument.category == category)
            .order_by(AdminDocument.file_name)
        ).scalars().all()
        return jsonify([{"id": doc.id, "name": doc.file_name} for doc in docs])
    except Exception as e:
        logger.error(f"Error fetching documents by category: {e}")
        raise DatabaseError("Failed to fetch documents")

@app.route('/api/docs/search', methods=['GET'])
@login_required
def search_docs():
    if current_user.email != Config.ADMIN_EMAIL: return jsonify({"error": "Unauthorized"}), 403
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
    if current_user.email != Config.ADMIN_EMAIL: return "Unauthorized", 403
    doc = db.session.get(AdminDocument, doc_id)
    if not doc: return "File not found.", 404
    return send_from_directory(ADMIN_DOCS_FOLDER, doc.file_name, as_attachment=True)

@app.route('/api/admin/view_doc/<int:doc_id>')
@login_required
def view_doc(doc_id):
    if current_user.email != Config.ADMIN_EMAIL: return "Unauthorized", 403
    doc = db.session.get(AdminDocument, doc_id)
    if not doc: return "File not found.", 404
    return send_from_directory(ADMIN_DOCS_FOLDER, doc.file_name)

@app.route('/api/admin/rename_doc/<int:doc_id>', methods=['POST'])
@login_required
@admin_required
@error_handler
@validate_json_request(required_fields=['new_name'])
def rename_doc(doc_id):
    """Rename an admin document."""
    try:
        doc = db.session.get(AdminDocument, doc_id)
        if not doc:
            raise ResourceNotFoundError("File not found")
        
        new_name = SecurityValidator.sanitize_input(
            request.json.get('new_name'),
            max_length=255
        )
        
        if not new_name:
            raise ValidationError("New name is required")
        
        # Preserve file extension
        _, old_ext = os.path.splitext(doc.file_name)
        new_name_base, new_ext = os.path.splitext(new_name)
        if new_ext.lower() != old_ext.lower():
            new_name = new_name_base + old_ext
        
        # Rename file on disk
        old_path = os.path.join(ADMIN_DOCS_FOLDER, doc.file_name)
        safe_new_name = FileValidator.get_safe_filename(new_name)
        new_path = os.path.join(ADMIN_DOCS_FOLDER, safe_new_name)
        
        if os.path.exists(old_path):
            os.rename(old_path, new_path)
        
        doc.file_name = safe_new_name
        db.session.commit()
        
        logger.info(f"Document renamed: {doc_id} to {safe_new_name}")
        return jsonify({"message": "File renamed.", "new_name": doc.file_name})
    
    except (ValidationError, ResourceNotFoundError):
        raise
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error renaming file: {e}")
        raise DatabaseError("Failed to rename file")

@app.route('/api/admin/delete_doc/<int:doc_id>', methods=['POST'])
@login_required
@admin_required
@error_handler
def delete_doc(doc_id):
    """Delete an admin document and its associated data."""
    try:
        doc = db.session.get(AdminDocument, doc_id)
        if not doc:
            raise ResourceNotFoundError("File not found")
        
        # Delete from vector database
        try:
            results = admin_collection.get(where={"document_id": str(doc.id)})
            if results['ids']:
                admin_collection.delete(ids=results['ids'])
        except Exception as e:
            logger.warning(f"Failed to delete vectors for doc {doc_id}: {e}")
        
        # Delete file from disk
        file_path = os.path.join(ADMIN_DOCS_FOLDER, doc.file_name)
        cleanup_temp_file(file_path)
        
        # Delete FAQs and document record
        db.session.execute(db.delete(FAQ).where(FAQ.document_id == doc_id))
        db.session.delete(doc)
        db.session.commit()
        
        logger.info(f"Document deleted: {doc.file_name}")
        return jsonify({"message": f"Successfully deleted '{doc.file_name}'."})
    
    except (ResourceNotFoundError):
        raise
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error deleting document {doc_id}: {e}")
        raise DatabaseError("Error during deletion")

# --- MAIN EXECUTION ---
if __name__ == '__main__':
    with app.app_context():
        try:
            db.create_all()
            logger.info("Database tables created successfully")
        except Exception as e:
            logger.error(f"Failed to create database tables: {e}")
            raise
    
    # Run with debug=False in production
    app.run(
        host='0.0.0.0',
        port=5001,
        debug=Config.DEBUG
    )

