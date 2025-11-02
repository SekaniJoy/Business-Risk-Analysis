const chatHistory = document.getElementById('chat-history');
const userInput = document.getElementById('user-input');
const sendButton = document.getElementById('send-button');
const resetButton = document.getElementById('reset-button');
const loadingIndicator = document.getElementById('loading-indicator');

// Function to enable/disable UI elements
const setChatActive = (isActive) => {
    sendButton.disabled = !isActive;
    userInput.disabled = !isActive;
    resetButton.disabled = !isActive;
    loadingIndicator.classList.toggle('hidden', isActive);
};

// Initialize button state
userInput.addEventListener('input', () => {
    sendButton.disabled = userInput.value.trim().length === 0;
});

// Helper to scroll to the bottom of the chat
const scrollToBottom = () => {
    chatHistory.scrollTop = chatHistory.scrollHeight;
};

// Function to render a message
const renderMessage = (role, content) => {
    const messageWrapper = document.createElement('div');
    messageWrapper.className = `flex ${role === 'user' ? 'justify-end' : 'justify-start'}`;

    const messageBubble = document.createElement('div');
    messageBubble.className = 'p-4 rounded-xl max-w-xs sm:max-w-md shadow-md text-sm';

    if (role === 'user') {
        messageBubble.classList.add('bg-blue-500', 'text-white');
        messageBubble.textContent = content; // textContent prevents HTML injection
    } else {
        messageBubble.classList.add('bg-gray-100', 'text-gray-800', 'ai-message');
        // Sanitize before inserting HTML from server
        const safe = window.DOMPurify ? DOMPurify.sanitize(content) : content;
        messageBubble.innerHTML = safe;
    }

    messageWrapper.appendChild(messageBubble);
    chatHistory.appendChild(messageWrapper);
    scrollToBottom();
};


// Function to handle the chat API call
const sendMessage = async (reset = false) => {
    const message = userInput.value.trim();

    if (!message && !reset) return;

    // Display user message if it's not a reset action
    if (!reset) {
        renderMessage('user', message);
        userInput.value = ''; // Clear input immediately
        sendButton.disabled = true; // Re-disable button
    }

    setChatActive(false); // Disable input while loading

    try {
        // Determine the request body
        const requestBody = {
            message: reset ? '' : message,
            reset: reset
        };

        const response = await fetch('/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(requestBody),
        });

        if (!response.ok) {
            const errorData = await response.json().catch(() => ({}));
            throw new Error(errorData.error || `HTTP error! status: ${response.status}`);
        }

        const data = await response.json();
        const botHtml = data.reply_html || data.reply || '';
        renderMessage('assistant', botHtml);


    } catch (error) {
        console.error('Fetch error:', error);
        // Display error message
        renderMessage('assistant', `<span class="text-red-500 font-bold">Error:</span> ${error.message}. Please check your Flask console for details, ensure the server is running, and that the OPENAI_API_KEY is correctly set.`);
    } finally {
        setChatActive(true); // Re-enable input
        // Re-check if the input field has content after loading
        sendButton.disabled = userInput.value.trim().length === 0;
    }
};

// Reset functionality
resetButton.addEventListener('click', () => {
    if (confirm("Are you sure you want to reset the chat history?")) {
        chatHistory.innerHTML = `
      <div class="flex justify-start">
        <div class="bg-gray-100 p-4 rounded-xl max-w-xs sm:max-w-md shadow-md text-sm ai-message">
          <h3 class="font-semibold mb-1">👋 Welcome!</h3>
          <p class="text-gray-700">
            I’m your <strong>Expert Business Analyst</strong>. I use frameworks like
            <strong>SWOT</strong>, <strong>PESTEL</strong>, <strong>Porter’s Five Forces</strong>,
            <strong>Financial</strong>, and <strong>Operational</strong> analysis.
          </p>
          <p class="mt-2">Tell me your business scenario and I’ll provide a concise, actionable assessment.</p>
        </div>
      </div>
    `;
        sendMessage(true); // reset on backend
    }
});


// Event listeners for sending message
sendButton.addEventListener('click', () => sendMessage(false));