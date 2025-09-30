document.addEventListener('DOMContentLoaded', () => {
    const historyItems = document.querySelectorAll('.history-item');
    const logoutForm = document.querySelector('.logout-form-sidebar');

    historyItems.forEach(item => {
        item.addEventListener('click', async (e) => {
            e.preventDefault();
            const conversationId = item.getAttribute('data-id');
            
            // This API call sets the session on the backend to this conversation
            await fetch(`/api/conversation/${conversationId}`);
            
            // Redirect to the chat page, which will now be populated with this conversation
            window.location.href = '/chat';
        });
    });
    
    logoutForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const response = await fetch('/api/logout', { method: 'POST' });
        const data = await response.json();
        if (data.redirect) window.location.href = data.redirect;
    });
});