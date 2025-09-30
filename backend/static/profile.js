document.addEventListener('DOMContentLoaded', () => {
    const passwordForm = document.getElementById('password-form');
    const pictureForm = document.getElementById('picture-form');
    const pwdMessage = document.getElementById('pwd-message');
    const picMessage = document.getElementById('pic-message');
    const profilePicPreview = document.getElementById('profile-pic-preview');
    const logoutForms = document.querySelectorAll('#logout-form, .logout-form-sidebar');

    passwordForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        pwdMessage.textContent = '';
        const current_password = document.getElementById('current_password').value;
        const new_password = document.getElementById('new_password').value;

        const response = await fetch('/api/profile/update', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ current_password, new_password }),
        });
        const data = await response.json();
        if (response.ok) {
            pwdMessage.textContent = data.message;
            pwdMessage.style.color = 'var(--accent-color)';
            passwordForm.reset();
        } else {
            pwdMessage.textContent = data.error;
            pwdMessage.style.color = 'var(--error-color)';
        }
    });

    pictureForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        picMessage.textContent = '';
        const fileInput = document.getElementById('profile_picture_input');
        if (fileInput.files.length === 0) {
            picMessage.textContent = 'Please select a file.';
            return;
        }
        const formData = new FormData();
        formData.append('profile_picture', fileInput.files[0]);

        const response = await fetch('/api/profile/upload_picture', {
            method: 'POST',
            body: formData,
        });
        const data = await response.json();
        if (response.ok) {
            picMessage.textContent = data.message;
            picMessage.style.color = 'var(--accent-color)';
            profilePicPreview.src = data.filepath + '?t=' + new Date().getTime(); // Bust cache
        } else {
            picMessage.textContent = data.error;
            picMessage.style.color = 'var(--error-color)';
        }
    });
    
    logoutForms.forEach(form => {
        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            const response = await fetch('/api/logout', { method: 'POST' });
            const data = await response.json();
            if (data.redirect) window.location.href = data.redirect;
        });
    });
});