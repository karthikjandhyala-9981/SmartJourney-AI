import api from './api';

export const plannerService = {
  // Generate an AI-powered trip itinerary based on user preferences
  generateTrip: async (params) => {
    const response = await api.post('/planner/generate', params, { timeout: 60000 });
    return response.data?.data ?? response.data;
  },

  // Regenerate or optimize an existing trip itinerary
  regenerateTrip: async (tripId, params = {}) => {
    const response = await api.post(`/planner/regenerate/${tripId}`, params, { timeout: 60000 });
    return response.data?.data ?? response.data;
  }
};

export const { generateTrip, regenerateTrip } = plannerService;
export default plannerService;
