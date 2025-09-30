document.addEventListener('DOMContentLoaded', () => {
    const historyContainer = document.getElementById('history-container');
    const paginationContainer = document.getElementById('pagination-container');
    const searchInput = document.getElementById('search-input');
    const searchBtn = document.getElementById('search-btn');
    const clearSearchBtn = document.getElementById('clear-search-btn');
    const prevPageBtn = document.getElementById('prev-page');
    const nextPageBtn = document.getElementById('next-page');
    const pageInfo = document.getElementById('page-info');
    const logoutForm = document.querySelector('.logout-form-sidebar');
    
    let currentPage = 1;
    let currentSearch = '';
    let totalPages = 1;
    
    // Load conversations
    async function loadConversations(page = 1, search = '') {
        try {
            historyContainer.innerHTML = '<div class="loading">Loading conversations...</div>';
            paginationContainer.style.display = 'none';
            
            const params = new URLSearchParams({
                page: page,
                per_page: 20
            });
            
            if (search) {
                params.append('search', search);
            }
            
            const response = await fetch(`/api/conversations?${params}`);
            const data = await response.json();
            
            if (!response.ok) {
                throw new Error(data.error || 'Failed to load conversations');
            }
            
            currentPage = data.page;
            totalPages = data.total_pages;
            
            if (data.conversations.length === 0) {
                historyContainer.innerHTML = '<div class="empty-state">No conversations found.</div>';
                return;
            }
            
            // Group conversations by date
            const grouped = groupByDate(data.conversations);
            
            // Render conversations
            let html = '';
            for (const [dateLabel, convs] of Object.entries(grouped)) {
                html += `<div class="date-group">${dateLabel}</div>`;
                convs.forEach(conv => {
                    html += `
                        <div class="history-item" data-id="${conv.conversation_id}">
                            <button class="delete-btn" data-id="${conv.conversation_id}" onclick="event.stopPropagation()">Delete</button>
                            <p class="history-title">${escapeHtml(conv.title)}</p>
                            <p class="history-preview">${escapeHtml(conv.preview)}</p>
                            <p class="history-time">${formatRelativeTime(conv.last_message_time)}</p>
                        </div>
                    `;
                });
            }
            
            historyContainer.innerHTML = html;
            
            // Add click handlers for conversation items
            document.querySelectorAll('.history-item').forEach(item => {
                item.addEventListener('click', async (e) => {
                    if (e.target.classList.contains('delete-btn')) return;
                    const conversationId = item.getAttribute('data-id');
                    await fetch(`/api/conversation/${conversationId}`);
                    window.location.href = '/chat';
                });
            });
            
            // Add delete handlers
            document.querySelectorAll('.delete-btn').forEach(btn => {
                btn.addEventListener('click', async (e) => {
                    e.stopPropagation();
                    const conversationId = btn.getAttribute('data-id');
                    if (confirm('Are you sure you want to delete this conversation?')) {
                        await deleteConversation(conversationId);
                    }
                });
            });
            
            // Update pagination
            if (totalPages > 1) {
                paginationContainer.style.display = 'flex';
                pageInfo.textContent = `Page ${currentPage} of ${totalPages}`;
                prevPageBtn.disabled = currentPage <= 1;
                nextPageBtn.disabled = currentPage >= totalPages;
            }
        } catch (error) {
            console.error('Error loading conversations:', error);
            historyContainer.innerHTML = `<div class="error">Error loading conversations: ${error.message}</div>`;
        }
    }
    
    // Delete conversation
    async function deleteConversation(conversationId) {
        try {
            const response = await fetch(`/api/conversation/${conversationId}`, {
                method: 'DELETE'
            });
            
            if (!response.ok) {
                const data = await response.json();
                throw new Error(data.error || 'Failed to delete conversation');
            }
            
            // Reload current page
            loadConversations(currentPage, currentSearch);
        } catch (error) {
            console.error('Error deleting conversation:', error);
            alert(`Error deleting conversation: ${error.message}`);
        }
    }
    
    // Group conversations by date
    function groupByDate(conversations) {
        const groups = {};
        const now = new Date();
        const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
        const yesterday = new Date(today);
        yesterday.setDate(yesterday.getDate() - 1);
        const weekAgo = new Date(today);
        weekAgo.setDate(weekAgo.getDate() - 7);
        
        conversations.forEach(conv => {
            const convDate = new Date(conv.last_message_time);
            const convDateOnly = new Date(convDate.getFullYear(), convDate.getMonth(), convDate.getDate());
            
            let label;
            if (convDateOnly.getTime() === today.getTime()) {
                label = 'Today';
            } else if (convDateOnly.getTime() === yesterday.getTime()) {
                label = 'Yesterday';
            } else if (convDate > weekAgo) {
                label = 'Last 7 days';
            } else if (convDate.getMonth() === now.getMonth() && convDate.getFullYear() === now.getFullYear()) {
                label = 'This month';
            } else {
                label = convDate.toLocaleDateString('en-US', { year: 'numeric', month: 'long' });
            }
            
            if (!groups[label]) {
                groups[label] = [];
            }
            groups[label].push(conv);
        });
        
        return groups;
    }
    
    // Format relative time
    function formatRelativeTime(isoString) {
        const date = new Date(isoString);
        const now = new Date();
        const diffMs = now - date;
        const diffMins = Math.floor(diffMs / 60000);
        const diffHours = Math.floor(diffMs / 3600000);
        const diffDays = Math.floor(diffMs / 86400000);
        
        if (diffMins < 1) return 'Just now';
        if (diffMins < 60) return `${diffMins} minute${diffMins > 1 ? 's' : ''} ago`;
        if (diffHours < 24) return `${diffHours} hour${diffHours > 1 ? 's' : ''} ago`;
        if (diffDays < 7) return `${diffDays} day${diffDays > 1 ? 's' : ''} ago`;
        
        return date.toLocaleDateString('en-US', { 
            year: 'numeric', 
            month: 'short', 
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit'
        });
    }
    
    // Escape HTML
    function escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }
    
    // Search
    searchBtn.addEventListener('click', () => {
        currentSearch = searchInput.value.trim();
        currentPage = 1;
        loadConversations(currentPage, currentSearch);
    });
    
    // Clear search
    clearSearchBtn.addEventListener('click', () => {
        searchInput.value = '';
        currentSearch = '';
        currentPage = 1;
        loadConversations(currentPage, currentSearch);
    });
    
    // Search on Enter key
    searchInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') {
            searchBtn.click();
        }
    });
    
    // Pagination
    prevPageBtn.addEventListener('click', () => {
        if (currentPage > 1) {
            loadConversations(currentPage - 1, currentSearch);
        }
    });
    
    nextPageBtn.addEventListener('click', () => {
        if (currentPage < totalPages) {
            loadConversations(currentPage + 1, currentSearch);
        }
    });
    
    // Logout
    logoutForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const response = await fetch('/api/logout', { method: 'POST' });
        const data = await response.json();
        if (data.redirect) window.location.href = data.redirect;
    });
    
    // Initial load
    loadConversations();
});