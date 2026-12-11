import api from './api';

export const weatherService = {
  // Fetch real-time weather and forecast for a specific destination/city
  getWeather: async (city) => {
    if (!city) {
      throw new Error('City parameter is required to fetch weather');
    }
    const response = await api.get('/weather', {
      params: { city }
    });
    return response.data?.data ?? response.data;
  }
};

export const { getWeather } = weatherService;
export default weatherService;
