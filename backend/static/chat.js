document.addEventListener('DOMContentLoaded', () => {
    // --- ELEMENT SELECTORS ---
    const userInput = document.getElementById('user-input');
    const sendBtn = document.getElementById('send-btn');
    const micBtn = document.getElementById('mic-btn');
    const chatBox = document.getElementById('chat-box');
    const newChatBtn = document.getElementById('new-chat-btn');
    const logoutForm = document.getElementById('logout-form');
    const uploadBtn = document.getElementById('upload-btn');
    const fileInput = document.getElementById('file-input');
    const uploadStatus = document.getElementById('upload-status');
    
    // Check if we are on the chat page before proceeding
    if (!chatBox) {
        return; // Do nothing if we're not on the chat page
    }
    const chatBoxWrapper = chatBox.querySelector('.chat-box-wrapper');
    let currentDocId = null;

    // --- WEB SPEECH API SETUP ---
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    let recognition;
    if (SpeechRecognition) {
        recognition = new SpeechRecognition();
        recognition.continuous = false;
        recognition.lang = 'en-US';
        recognition.interimResults = false;

        recognition.onresult = (event) => {
            const transcript = event.results[event.results.length - 1][0].transcript.trim();
            userInput.value = transcript;
            sendMessage();
        };
        recognition.onerror = (event) => {
            micBtn.classList.remove('active');
        };
        recognition.onend = () => {
            micBtn.classList.remove('active');
        };
    }

    // --- FUNCTIONS ---
    const appendMessage = (content, className, isHTML = false) => {
        const messageDiv = document.createElement("div");
        messageDiv.className = `chat-message ${className}`;
        if (isHTML) {
            messageDiv.innerHTML = content;
        } else {
            const p = document.createElement('p');
            p.textContent = content;
            messageDiv.appendChild(p);
        }
        chatBoxWrapper.appendChild(messageDiv);
        chatBox.scrollTop = chatBox.scrollHeight;
        return messageDiv;
    };

    const sendMessage = async () => {
        const query = userInput.value.trim();
        if (!query) return;
        appendMessage(query, "user-message");
        userInput.value = "";
        const loadingIndicator = appendMessage('<span class="loader"></span>', "bot-message", true);
        try {
            const response = await fetch('/api/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ query: query, doc_id: currentDocId }),
            });
            const data = await response.json();
            const formattedAnswer = data.answer ? marked.parse(data.answer) : "Sorry, an issue occurred.";
            const speakerIcon = 'speechSynthesis' in window ? `<button class="speaker-btn" data-text="${data.answer ? data.answer.replace(/"/g, '&quot;') : ''}" title="Read aloud"><svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3c0-1.77-1.02-3.29-2.5-4.03v8.05c1.48-.73 2.5-2.25 2.5-4.02zM14 3.23v2.06c2.89.86 5 3.54 5 6.71s-2.11 5.85-5 6.71v2.06c4.01-.91 7-4.49 7-8.77s-2.99-7.86-7-8.77z"/></svg></button>` : '';
            const feedbackHTML = currentDocId ? '' : `<div class="feedback-container">${speakerIcon}<button class="feedback-btn" data-chat-id="${data.chat_id}" data-rating="1">👍</button><button class="feedback-btn" data-chat-id="${data.chat_id}" data-rating="-1">👎</button><span class="feedback-thanks" style="display:none;">Thanks!</span></div>`;
            loadingIndicator.innerHTML = formattedAnswer + feedbackHTML;
        } catch (error) {
            loadingIndicator.innerHTML = "<p>Sorry, something went wrong.</p>";
        }
    };
    
    const handleFileUpload = async () => {
        const file = fileInput.files[0];
        if (!file) return;
        uploadStatus.innerHTML = `Processing <i>${file.name}</i>...`;
        const formData = new FormData();
        formData.append("file", file);
        try {
            const response = await fetch('/api/upload', { method: 'POST', body: formData });
            const data = await response.json();
            if (response.ok) {
                uploadStatus.textContent = data.message;
                appendMessage("Your document is ready. What would you like to know?", "bot-message");
            } else { throw new Error(data.error); }
        } catch (error) {
            uploadStatus.textContent = `Error: ${error.message}`;
        }
    };

    const handleNewChat = async () => {
        await fetch('/api/new_chat', { method: 'POST' });
        window.location.href = '/chat';
    };

    const handleLogout = async (e) => {
        e.preventDefault();
        const response = await fetch('/api/logout', { method: 'POST' });
        const data = await response.json();
        if (data.redirect) window.location.href = data.redirect;
    };
    
    const checkDocumentMode = async () => {
        const params = new URLSearchParams(window.location.search);
        const docId = params.get('doc_id');
        if (docId) {
            currentDocId = docId;
            let docName = `document (ID: ${docId})`;
            try {
                const response = await fetch(`/api/docs/get_name/${docId}`);
                if (response.ok) {
                    const data = await response.json();
                    docName = `'${data.name}'`;
                }
            } catch (e) { console.error("Could not fetch doc name"); }

            const docTitle = document.createElement('div');
            docTitle.className = 'chat-doc-title';
            docTitle.innerHTML = `You are now chatting exclusively with <strong>${docName}</strong>. Your questions will be answered only from this file.`;
            chatBoxWrapper.prepend(docTitle);
            if(uploadBtn) uploadBtn.style.display = 'none';
            if(newChatBtn) newChatBtn.textContent = 'Exit Document Chat';
        }
    };

    // --- EVENT LISTENERS ---
    sendBtn.addEventListener('click', sendMessage);
    userInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') sendMessage(); });
    micBtn.addEventListener('click', () => {
        if (recognition) {
            micBtn.classList.add('active');
            recognition.start();
        } else {
            alert("Sorry, your browser doesn't support voice recognition.");
        }
    });
    newChatBtn.addEventListener('click', handleNewChat);
    uploadBtn.addEventListener('click', () => fileInput.click());
    fileInput.addEventListener('change', handleFileUpload);
    logoutForm.addEventListener('submit', handleLogout);

    chatBox.addEventListener('click', (e) => {
        if (e.target.matches('.feedback-btn')) {
            const btn = e.target;
            const chatId = btn.getAttribute('data-chat-id');
            const rating = parseInt(btn.getAttribute('data-rating'), 10);
            const parent = btn.parentElement;
            parent.querySelectorAll('.feedback-btn').forEach(b => b.disabled = true);
            parent.querySelector('.feedback-thanks').style.display = 'inline';
            fetch('/api/chat/rate', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ chat_id: chatId, rating: rating }),
            });
        }
        
        // Handle speaker button clicks
        if (e.target.closest('.speaker-btn')) {
            const btn = e.target.closest('.speaker-btn');
            const textToSpeak = btn.getAttribute('data-text');
            
            if (btn.classList.contains('speaking')) {
                // Stop speech
                speechSynthesis.cancel();
                btn.classList.remove('speaking');
                btn.title = 'Read aloud';
            } else {
                // Start speech
                speechSynthesis.cancel(); // Cancel any ongoing speech first
                const utterance = new SpeechSynthesisUtterance(textToSpeak);
                utterance.lang = 'en-US';
                utterance.rate = 1.2;
                utterance.onend = () => {
                    btn.classList.remove('speaking');
                    btn.title = 'Read aloud';
                };
                utterance.onerror = () => {
                    btn.classList.remove('speaking');
                    btn.title = 'Read aloud';
                };
                speechSynthesis.speak(utterance);
                btn.classList.add('speaking');
                btn.title = 'Stop reading';
            }
        }
    });

    checkDocumentMode();
    chatBox.scrollTop = chatBox.scrollHeight;
});

