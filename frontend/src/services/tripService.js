import api from './api';

export const tripService = {
  // Get all trips for the authenticated user
  getTrips: async (params = {}) => {
    const response = await api.get('/trips', { params });
    return response.data?.data ?? response.data;
  },

  // Create a new trip
  createTrip: async (data) => {
    const response = await api.post('/trips', data);
    return response.data?.data ?? response.data;
  },

  // Get single trip by ID
  getTrip: async (id) => {
    const response = await api.get(`/trips/${id}`);
    return response.data?.data ?? response.data;
  },

  // Update trip by ID
  updateTrip: async (id, data) => {
    const response = await api.put(`/trips/${id}`, data);
    return response.data?.data ?? response.data;
  },

  // Delete trip by ID
  deleteTrip: async (id) => {
    const response = await api.delete(`/trips/${id}`);
    return response.data?.data ?? response.data;
  },

  // Download PDF summary for a trip
  downloadPdf: async (id, filename = `trip-${id}.pdf`) => {
    const response = await api.get(`/trips/${id}/pdf`, {
      responseType: 'blob'
    });

    // Create a blob URL and trigger download
    const blob = new Blob([response.data], { type: 'application/pdf' });
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', filename);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);

    return response.data?.data ?? response.data;
  }
};

export const {
  getTrips,
  createTrip,
  getTrip,
  updateTrip,
  deleteTrip,
  downloadPdf
} = tripService;

export default tripService;
