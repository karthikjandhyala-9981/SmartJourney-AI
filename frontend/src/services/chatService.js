import api from './api';

export const chatService = {
  // Send message to the AI Travel Assistant
  sendMessage: async (message, sessionId = null, context = {}) => {
    const response = await api.post('/chat/message', {
      message,
      sessionId,
      context
    });
    return response.data?.data ?? response.data;
  },

  // Fetch chat history for an existing session
  getChatHistory: async (sessionId = null) => {
    const response = await api.get('/chat/history', {
      params: sessionId ? { sessionId } : {}
    });
    return response.data?.data ?? response.data;
  },

  // Clear or reset current chat session
  clearChat: async (sessionId = null) => {
    const response = await api.post('/chat/clear', {
      sessionId
    });
    return response.data?.data ?? response.data;
  }
};

export const { sendMessage, getChatHistory, clearChat } = chatService;
export default chatService;
