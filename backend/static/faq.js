document.addEventListener('DOMContentLoaded', () => {
    const categoryList = document.getElementById('category-list');
    const questionList = document.getElementById('question-list-items');
    const searchInput = document.getElementById('faq-search-input');
    const trendingList = document.getElementById('trending-list');
    const logoutForm = document.getElementById('logout-form');

    let debounceTimer;
    let lastSelectedCategory = null;

    // --- EVENT LISTENERS ---
    searchInput.addEventListener('input', (e) => {
        clearTimeout(debounceTimer);
        const searchTerm = e.target.value;
        document.querySelectorAll('.category-button').forEach(btn => btn.classList.remove('active'));
        if (searchTerm.length < 3) {
            if (lastSelectedCategory) {
                fetchQuestions(lastSelectedCategory);
            } else {
                questionList.innerHTML = '<p class="faq-placeholder">Select a category or type at least 3 characters to search.</p>';
            }
            return;
        }
        questionList.innerHTML = '<p class="faq-placeholder">Generating dynamic FAQs...</p>';
        debounceTimer = setTimeout(() => { generateDynamicFaqs(searchTerm); }, 500);
    });

    if(logoutForm) {
        logoutForm.addEventListener('submit', handleLogout);
    }
    
    // --- FUNCTIONS ---
    const fetchTrending = async () => {
        if (!trendingList) return;
        try {
            const response = await fetch('/api/faq/trending');
            const questions = await response.json();
            trendingList.innerHTML = '';
            if (questions.length > 0) {
                const ul = document.createElement('ul');
                questions.forEach(q => {
                    const li = document.createElement('li');
                    li.textContent = q.question;
                    ul.appendChild(li);
                });
                trendingList.appendChild(ul);
            } else {
                trendingList.innerHTML = '<p>No trending questions this week.</p>';
            }
        } catch (error) {
            trendingList.innerHTML = '<p>Could not load trending topics.</p>';
        }
    };

    const fetchCategories = async () => {
        try {
            const response = await fetch('/api/faq/categories');
            const categories = await response.json();
            categoryList.innerHTML = '';
            categories.forEach(category => {
                const button = document.createElement('button');
                button.className = 'category-button';
                button.textContent = category;
                button.addEventListener('click', (event) => {
                    searchInput.value = '';
                    fetchQuestions(category, event);
                });
                categoryList.appendChild(button);
            });
        } catch (error) {
            categoryList.innerHTML = "<p>Could not load categories.</p>";
        }
    };

    const fetchQuestions = async (category, event) => {
        lastSelectedCategory = category;
        document.querySelectorAll('.category-button').forEach(btn => btn.classList.remove('active'));
        if (event && event.target) event.target.classList.add('active');
        questionList.innerHTML = '<p>Loading questions...</p>';
        try {
            const response = await fetch(`/api/faq/questions/${category}`);
            const qa_pairs = await response.json();
            renderFaqs(qa_pairs, `No pre-generated FAQs found for "${category}".`);
        } catch (error) {
            questionList.innerHTML = "<p class='faq-placeholder error'>Could not load questions.</p>";
        }
    };
    
    const generateDynamicFaqs = async (term) => {
        lastSelectedCategory = null;
        try {
            const response = await fetch('/api/faq/generate_dynamic', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ term: term }),
            });
            const qa_pairs = await response.json();
            renderFaqs(qa_pairs, `No specific FAQs found for "${term}".`);
        } catch (error) {
            questionList.innerHTML = "<p class='faq-placeholder error'>Could not generate FAQs.</p>";
        }
    };
    
    const renderFaqs = (qa_pairs, emptyMessage) => {
        questionList.innerHTML = '';
        if (qa_pairs.length > 0) {
            qa_pairs.forEach(qa => {
                const details = document.createElement('details');
                details.className = 'faq-item';
                const summary = document.createElement('summary');
                summary.className = 'faq-question';
                summary.textContent = qa.question;
                const answer = document.createElement('div');
                answer.className = 'faq-answer';
                answer.innerHTML = marked.parse(qa.answer);
                details.appendChild(summary);
                details.appendChild(answer);
                questionList.appendChild(details);
            });
        } else {
            questionList.innerHTML = `<p class="faq-placeholder">${emptyMessage}</p>`;
        }
    };
    
    async function handleLogout(e) {
        e.preventDefault();
        const response = await fetch('/api/logout', { method: 'POST' });
        const data = await response.json();
        if (data.redirect) window.location.href = data.redirect;
    }
    
    fetchCategories();
    fetchTrending();
});