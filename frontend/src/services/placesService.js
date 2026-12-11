import api from './api';

export const placesService = {
  // Search places by query text (Google Places when configured, OpenStreetMap fallback otherwise)
  searchPlaces: async (query, params = {}) => {
    const response = await api.get('/places/search', {
      params: { query, ...params }
    });
    return response.data?.data ?? response.data;
  },

  // Get nearby points of interest based on coordinates or destination
  getNearby: async (params = {}) => {
    const response = await api.get('/places/nearby', {
      params
    });
    return response.data?.data ?? response.data;
  },

  // Get detailed place metadata, reviews, opening hours, photos
  getPlaceDetails: async (placeId) => {
    const response = await api.get(`/places/${placeId}`);
    return response.data?.data ?? response.data;
  },

  // Calculate route distance, duration, coordinates, Google Maps & Uber links
  calculateRoute: async ({ origin, destination, mode = 'driving' }) => {
    const response = await api.post('/maps/routes', {
      origin,
      destination,
      mode
    });
    return response.data?.data ?? response.data;
  },

  // Prepare an official Uber universal ride deep link & Google Maps directions URL
  prepareUberLink: async ({ pickup, dropoff, pickup_coords, dropoff_coords }) => {
    const response = await api.post('/maps/uber-link', {
      pickup,
      dropoff,
      pickup_coords,
      dropoff_coords
    });
    return response.data?.data ?? response.data;
  },

  // Prepare a pre-filled redBus search URL, route summary & State RTC links
  prepareRedbusLink: async ({ origin, destination, journey_date, bus_preference, passengers }) => {
    const response = await api.post('/maps/redbus-link', {
      origin,
      destination,
      journey_date,
      bus_preference,
      passengers
    });
    return response.data?.data ?? response.data;
  }
};

export const {
  searchPlaces,
  getNearby,
  getPlaceDetails,
  calculateRoute,
  prepareUberLink,
  prepareRedbusLink
} = placesService;
export default placesService;
