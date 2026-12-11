import api from './api';

export const dashboardService = {
  // Get aggregated dashboard statistics, recent trips, upcoming bookings, and weather highlights
  getDashboard: async () => {
    const response = await api.get('/dashboard');
    return response.data?.data ?? response.data;
  }
};

export const { getDashboard } = dashboardService;
export default dashboardService;
