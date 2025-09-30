document.addEventListener('DOMContentLoaded', () => {
    const categoryList = document.getElementById('category-list');
    const documentList = document.getElementById('document-list');
    const searchInput = document.getElementById('doc-search-input');
    const logoutForm = document.getElementById('logout-form');
    let debounceTimer;

    const renderDocuments = (docs) => {
        documentList.innerHTML = '';
        if (docs.length === 0) {
            documentList.innerHTML = '<p class="faq-placeholder">No documents found.</p>';
            return;
        }
        docs.forEach(doc => {
            const docItem = document.createElement('div');
            docItem.className = 'doc-item';
            docItem.id = `doc-item-${doc.id}`;
            docItem.innerHTML = `
                <span class="doc-name">${doc.name}</span>
                <div class="doc-actions">
                    <button class="kebab-btn" data-doc-id="${doc.id}">⋮</button>
                    <div class="dropdown-menu" id="dropdown-${doc.id}">
                        <a href="/api/admin/view_doc/${doc.id}" target="_blank">View</a>
                        <a href="/api/admin/download_doc/${doc.id}">Download</a>
                        <a href="#" class="rename-btn" data-id="${doc.id}" data-name="${doc.name}">Rename</a>
                        <a href="/admin/chat?doc_id=${doc.id}" class="chat-doc-btn">Chat with Doc</a>
                        <a href="#" class="delete-btn" data-id="${doc.id}">Delete</a>
                    </div>
                </div>
            `;
            documentList.appendChild(docItem);
        });
    };

    const fetchAllDocuments = async (event) => {
        document.querySelectorAll('.category-button').forEach(btn => btn.classList.remove('active'));
        if (event && event.target) event.target.classList.add('active');

        documentList.innerHTML = '<p class="faq-placeholder">Loading all documents...</p>';
        try {
            const response = await fetch('/api/docs/all');
            const docs = await response.json();
            renderDocuments(docs);
        } catch (error) {
            documentList.innerHTML = "<p class='faq-placeholder error'>Could not load documents.</p>";
        }
    };

    const fetchCategories = async () => {
        try {
            const response = await fetch('/api/docs/categories');
            const categories = await response.json();
            categoryList.innerHTML = ''; // Clear loading message

            // Create and add "All Documents" button
            const allButton = document.createElement('button');
            allButton.className = 'category-button active'; // Active by default
            allButton.textContent = 'All Documents';
            allButton.addEventListener('click', (event) => fetchAllDocuments(event));
            categoryList.appendChild(allButton);

            // Add other category buttons
            categories.forEach(category => {
                const button = document.createElement('button');
                button.className = 'category-button';
                button.textContent = category;
                button.addEventListener('click', (event) => fetchDocuments(category, event));
                categoryList.appendChild(button);
            });
        } catch (error) {
            categoryList.innerHTML = "<p>Could not load categories.</p>";
        }
    };

    const fetchDocuments = async (category, event) => {
        document.querySelectorAll('.category-button').forEach(btn => btn.classList.remove('active'));
        if (event && event.target) event.target.classList.add('active');
        documentList.innerHTML = `<p class="faq-placeholder">Loading documents for ${category}...</p>`;
        try {
            const response = await fetch(`/api/docs/by_category/${category}`);
            const docs = await response.json();
            renderDocuments(docs);
        } catch (error) {
            documentList.innerHTML = "<p class='faq-placeholder error'>Could not load documents.</p>";
        }
    };
    
    const searchDocs = async (term) => {
        try {
            const response = await fetch(`/api/docs/search?q=${term}`);
            const docs = await response.json();
            renderDocuments(docs);
        } catch (error) {
            documentList.innerHTML = "<p class='faq-placeholder error'>Search failed.</p>";
        }
    };
    
    searchInput.addEventListener('input', (e) => {
        clearTimeout(debounceTimer);
        const term = e.target.value;
        document.querySelectorAll('.category-button').forEach(btn => btn.classList.remove('active'));
        if (term.length < 2) {
            documentList.innerHTML = '<p class="faq-placeholder">Type 2 or more characters to search.</p>';
            return;
        }
        documentList.innerHTML = '<p class="faq-placeholder">Searching...</p>';
        debounceTimer = setTimeout(() => searchDocs(term), 300);
    });

    document.body.addEventListener('click', (e) => {
        if (e.target.classList.contains('kebab-btn')) {
            document.querySelectorAll('.dropdown-menu').forEach(menu => menu.classList.remove('show'));
            const docId = e.target.getAttribute('data-doc-id');
            document.getElementById(`dropdown-${docId}`).classList.toggle('show');
        } else if (!e.target.closest('.doc-actions')) {
            document.querySelectorAll('.dropdown-menu').forEach(menu => menu.classList.remove('show'));
        }
        if (e.target.classList.contains('rename-btn')) {
            e.preventDefault();
            handleRename(e.target.getAttribute('data-id'), e.target.getAttribute('data-name'));
        }
        if (e.target.classList.contains('delete-btn')) {
            e.preventDefault();
            handleDelete(e.target.getAttribute('data-id'));
        }
    });

    async function handleRename(docId, currentName) {
        const newName = prompt("Enter the new file name:", currentName);
        if (newName && newName.trim() !== "" && newName !== currentName) {
            try {
                const response = await fetch(`/api/admin/rename_doc/${docId}`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ new_name: newName })
                });
                const data = await response.json();
                if (response.ok) {
                    const docItem = document.getElementById(`doc-item-${docId}`);
                    docItem.querySelector('.doc-name').textContent = data.new_name;
                    docItem.querySelector('.rename-btn').setAttribute('data-name', data.new_name);
                    alert('File renamed successfully!');
                } else { throw new Error(data.error); }
            } catch (error) {
                alert(`Error: ${error.message}`);
            }
        }
    }

    async function handleDelete(docId) {
        if (confirm("Are you sure you want to permanently delete this document and all its data?")) {
            try {
                const response = await fetch(`/api/admin/delete_doc/${docId}`, {
                    method: 'POST',
                });
                const data = await response.json();
                if (response.ok) {
                    document.getElementById(`doc-item-${docId}`).remove();
                    alert(data.message);
                } else {
                    throw new Error(data.error);
                }
            } catch (error) {
                alert(`Error: ${error.message}`);
            }
        }
    }

    async function handleLogout(e) {
        e.preventDefault();
        const response = await fetch('/api/logout', { method: 'POST' });
        const data = await response.json();
        if (data.redirect) window.location.href = data.redirect;
    }

    if(logoutForm) {
        logoutForm.addEventListener('submit', handleLogout);
    }

    // Initial Load
    fetchCategories();
    fetchAllDocuments(); // Load all documents by default
});

