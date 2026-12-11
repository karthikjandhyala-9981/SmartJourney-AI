import api from './api';

export const wishlistService = {
  // Get all items in the user's travel wishlist
  getWishlist: async () => {
    const response = await api.get('/wishlist');
    return response.data?.data ?? response.data;
  },

  // Add a destination, place, or trip idea to the wishlist
  addToWishlist: async (item) => {
    const response = await api.post('/wishlist', item);
    return response.data?.data ?? response.data;
  },

  // Remove an item from the wishlist
  removeFromWishlist: async (id) => {
    const response = await api.delete(`/wishlist/${id}`);
    return response.data?.data ?? response.data;
  }
};

export const { getWishlist, addToWishlist, removeFromWishlist } = wishlistService;
export default wishlistService;
