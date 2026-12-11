import api from './api';

export const budgetService = {
  // Get budget summary and breakdown for a trip
  getBudget: async (tripId) => {
    const response = await api.get('/budget', {
      params: tripId ? { tripId } : {}
    });
    return response.data?.data ?? response.data;
  },

  // Log an expense against a trip
  addExpense: async (tripId, expense) => {
    const response = await api.post('/budget/expenses', {
      tripId,
      ...expense
    });
    return response.data?.data ?? response.data;
  }
};

export const { getBudget, addExpense } = budgetService;
export default budgetService;
