import api from './api';

export const reviewService = {
  // Get reviews (filter by placeId, tripId, or user)
  getReviews: async (params = {}) => {
    const response = await api.get('/reviews', { params });
    return response.data?.data ?? response.data;
  },

  // Submit a new review
  submitReview: async (data) => {
    const response = await api.post('/reviews', data);
    return response.data?.data ?? response.data;
  },

  // Edit an existing review
  editReview: async (id, data) => {
    const response = await api.put(`/reviews/${id}`, data);
    return response.data?.data ?? response.data;
  },

  // Delete a review
  deleteReview: async (id) => {
    const response = await api.delete(`/reviews/${id}`);
    return response.data?.data ?? response.data;
  }
};

export const { getReviews, submitReview, editReview, deleteReview } = reviewService;
export default reviewService;
