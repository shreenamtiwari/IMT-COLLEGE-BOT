document.addEventListener('DOMContentLoaded', () => {
    // --- ELEMENT SELECTORS ---
    const logoutForm = document.getElementById('logout-form');
    const docUploadForm = document.getElementById('doc-upload-form');
    const categorySelect = document.getElementById('doc-category');
    const otherCategoryInput = document.getElementById('other-category');
    const docUploadMessage = document.getElementById('doc-upload-message');

    // --- EVENT LISTENERS ---
    if (logoutForm) {
        logoutForm.addEventListener('submit', handleLogout);
    }
    if (docUploadForm) {
        docUploadForm.addEventListener('submit', handleDocUpload);
    }
    if (categorySelect) {
        categorySelect.addEventListener('change', () => {
            otherCategoryInput.style.display = (categorySelect.value === 'Other') ? 'block' : 'none';
        });
    }

    document.body.addEventListener('click', (e) => {
        if (e.target.classList.contains('kebab-btn')) {
            const docId = e.target.getAttribute('data-doc-id');
            document.getElementById(`dropdown-${docId}`).classList.toggle('show');
        } else if (!e.target.closest('.doc-actions')) {
            document.querySelectorAll('.dropdown-menu').forEach(menu => menu.classList.remove('show'));
        }
        
        if (e.target.classList.contains('rename-btn')) {
            e.preventDefault();
            const docId = e.target.getAttribute('data-id');
            const currentName = e.target.getAttribute('data-name');
            handleRename(docId, currentName);
        }

        if (e.target.classList.contains('delete-btn')) {
            e.preventDefault();
            const docId = e.target.getAttribute('data-id');
            handleDelete(docId);
        }
    });

    // --- FUNCTIONS ---
    async function handleLogout(e) {
        e.preventDefault();
        const response = await fetch('/api/logout', { method: 'POST' });
        const data = await response.json();
        if (data.redirect) {
            window.location.href = data.redirect;
        }
    }
    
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

    async function handleDocUpload(e) {
        e.preventDefault();
        docUploadMessage.textContent = 'Uploading...';
        const file = document.getElementById('doc-file').files[0];
        let category = categorySelect.value;
        if (category === 'Other') {
            category = otherCategoryInput.value.trim();
        }
        if (!file || !category) {
            docUploadMessage.textContent = 'File and category are required.';
            return;
        }
        const formData = new FormData();
        formData.append('file', file);
        formData.append('category', category);

        try {
            const response = await fetch('/api/admin/upload_doc', { method: 'POST', body: formData });
            const data = await response.json();
            if (response.ok) {
                docUploadMessage.textContent = data.message;
                docUploadMessage.style.color = 'var(--accent-color)';
                setTimeout(() => window.location.reload(), 1500); // Reload to see new doc in list
            } else { throw new Error(data.error); }
        } catch (error) {
            docUploadMessage.textContent = `Error: ${error.message}`;
            docUploadMessage.style.color = 'var(--error-color)';
        }
    }

    // Fetch dashboard data
    const fetchData = async () => {
        try {
            const response = await fetch('/api/admin/data');
            const data = await response.json();

            document.getElementById('total-users').textContent = data.total_users;
            document.getElementById('active-users').textContent = data.active_users;

            // Render Chart
            const ctx = document.getElementById('query-chart').getContext('2d');
            new Chart(ctx, {
                type: 'line',
                data: {
                    labels: data.analytics.map(d => d.date),
                    datasets: [{
                        label: 'Queries per Day',
                        data: data.analytics.map(d => d.count),
                        borderColor: '#8ab4f8',
                        tension: 0.1,
                    }]
                },
            });

            // Render Table
            const tableBody = document.querySelector('#recent-users-table tbody');
            tableBody.innerHTML = '';
            data.recent_users.forEach(user => {
                const row = `<tr><td>${user.email}</td><td>${user.joined}</td></tr>`;
                tableBody.innerHTML += row;
            });
        } catch (error) {
            console.error("Failed to fetch admin data:", error);
        }
    };
    
    if (document.getElementById('total-users')) {
        fetchData();
    }
});