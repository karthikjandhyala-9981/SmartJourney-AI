import api from './api';

export const bookingService = {
  // List user bookings with optional filters (trip_id, booking_type, status, q, date_from, date_to, sort_by, order)
  getBookings: async (params = {}) => {
    const response = await api.get('/bookings', { params });
    return response.data?.data ?? response.data;
  },

  // Get booking statistics and INR budget summary
  getBookingSummary: async (params = {}) => {
    const response = await api.get('/bookings/summary', { params });
    return response.data?.data ?? response.data;
  },

  // Get bookings and budget summary for a specific owned trip
  getTripBookings: async (tripId) => {
    const response = await api.get(`/bookings/trip/${tripId}`);
    return response.data?.data ?? response.data;
  },

  // Get single booking record
  getBooking: async (id) => {
    const response = await api.get(`/bookings/${id}`);
    return response.data?.data ?? response.data;
  },

  // Create a new reservation record
  createBooking: async (data) => {
    const response = await api.post('/bookings', data);
    return response.data?.data ?? response.data;
  },

  // Update an existing reservation record
  updateBooking: async (id, data) => {
    const response = await api.put(`/bookings/${id}`, data);
    return response.data?.data ?? response.data;
  },

  // Delete a reservation record
  deleteBooking: async (id) => {
    const response = await api.delete(`/bookings/${id}`);
    return response.data?.data ?? response.data;
  },

  // Download reservation summary PDF in memory
  downloadPdf: async (id, filename = `booking-${id}.pdf`) => {
    const response = await api.get(`/bookings/${id}/pdf`, {
      responseType: 'blob'
    });

    const blob = new Blob([response.data], { type: 'application/pdf' });
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', filename);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);

    return true;
  }
};

export const {
  getBookings,
  getBookingSummary,
  getTripBookings,
  getBooking,
  createBooking,
  updateBooking,
  deleteBooking,
  downloadPdf
} = bookingService;
export default bookingService;
