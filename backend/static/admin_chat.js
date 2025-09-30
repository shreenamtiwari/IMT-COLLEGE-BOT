document.addEventListener('DOMContentLoaded', () => {
    const userInput = document.getElementById('user-input');
    const sendBtn = document.getElementById('send-btn');
    const chatBox = document.getElementById('chat-box');
    const chatBoxWrapper = chatBox.querySelector('.chat-box-wrapper');
    const newChatBtn = document.getElementById('new-chat-btn');
    const logoutForm = document.getElementById('logout-form');
    
    let currentDocId = null; // Variable to hold the specific document ID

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
            
            if(newChatBtn) newChatBtn.textContent = 'Exit Document Chat';
        }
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
                body: JSON.stringify({ 
                    query: query,
                    doc_id: currentDocId // Send the doc_id if it exists
                }),
            });
            const data = await response.json();
            const formattedAnswer = data.answer ? marked.parse(data.answer) : "Sorry, an error occurred.";
            loadingIndicator.innerHTML = formattedAnswer;
        } catch (error) {
            loadingIndicator.innerHTML = "<p>Sorry, something went wrong.</p>";
        }
    };
    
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

    const handleLogout = async (e) => {
        e.preventDefault();
        const response = await fetch('/api/logout', { method: 'POST' });
        const data = await response.json();
        if (data.redirect) window.location.href = data.redirect;
    };

    // Event Listeners
    if(sendBtn) sendBtn.addEventListener('click', sendMessage);
    if(userInput) userInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') sendMessage(); });
    if(logoutForm) logoutForm.addEventListener('submit', handleLogout);
    
    // The "New Chat" button will now always take the admin back to their general test chat page
    if(newChatBtn) newChatBtn.addEventListener('click', () => { window.location.href = '/admin/chat'; });

    checkDocumentMode(); // Call this on page load
});
