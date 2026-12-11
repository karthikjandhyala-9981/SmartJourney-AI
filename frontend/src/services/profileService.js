import api from './api';

export const profileService = {
  // Retrieve user profile data
  getProfile: async () => {
    const response = await api.get('/profile');
    return response.data?.data ?? response.data;
  },

  // Update profile details (name, bio, contact, home base)
  updateProfile: async (data) => {
    const response = await api.put('/profile', data);
    return response.data?.data ?? response.data;
  },

  // Retrieve user travel preferences (pace, budget, interests)
  getPreferences: async () => {
    const response = await api.get('/profile/preferences');
    return response.data?.data ?? response.data;
  },

  // Update user travel preferences
  updatePreferences: async (preferences) => {
    const response = await api.put('/profile/preferences', { preferences });
    return response.data?.data ?? response.data;
  }
};

export const {
  getProfile,
  updateProfile,
  getPreferences,
  updatePreferences
} = profileService;

export default profileService;
