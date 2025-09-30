// ... (code is largely the same, but updated to handle new fields)
document.addEventListener('DOMContentLoaded', () => {
    const loginForm = document.getElementById('login-form');
    const signupForm = document.getElementById('signup-form');
    const errorMessage = document.getElementById('error-message');

    const handleAuth = async (url, body) => {
        try {
            const response = await fetch(url, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body),
            });
            const data = await response.json();
            if (response.ok) {
                if (data.redirect) window.location.href = data.redirect;
                else window.location.href = '/login';
            } else {
                errorMessage.textContent = data.error;
            }
        } catch (error) {
            errorMessage.textContent = 'Could not connect to server.';
        }
    };

    if (loginForm) {
        loginForm.addEventListener('submit', (e) => {
            e.preventDefault();
            const login_identifier = document.getElementById('login_identifier').value;
            const password = document.getElementById('password').value;
            handleAuth('/api/login', { login_identifier, password });
        });
    }

    if (signupForm) {
        signupForm.addEventListener('submit', (e) => {
            e.preventDefault();
            const first_name = document.getElementById('first_name').value;
            const last_name = document.getElementById('last_name').value;
            const phone_number = document.getElementById('phone_number').value;
            const email = document.getElementById('email').value;
            const password = document.getElementById('password').value;
            handleAuth('/api/signup', { first_name, last_name, phone_number, email, password });
        });
    }
});