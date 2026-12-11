import { createContext, useState, useEffect, useCallback } from 'react';
import {
  signInWithPopup,
  signOut,
  onAuthStateChanged
} from 'firebase/auth';
import { doc, getDoc, setDoc, serverTimestamp } from 'firebase/firestore';
import { auth, db, googleProvider } from '../firebase/config';
import api from '../services/api';

export const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [currentUser, setCurrentUser] = useState(null);
  const [userProfile, setUserProfile] = useState(null);
  const [loading, setLoading] = useState(true);

  // Fetch or create user profile in Firestore
  const fetchUserProfile = useCallback(async (user) => {
    if (!user) {
      setUserProfile(null);
      return null;
    }

    try {
      const userRef = doc(db, 'users', user.uid);
      const docSnap = await getDoc(userRef);

      if (docSnap.exists()) {
        const profileData = docSnap.data();
        setUserProfile(profileData);
        return profileData;
      } else {
        const newProfile = {
          uid: user.uid,
          email: user.email,
          displayName: user.displayName || 'Traveler',
          photoURL: user.photoURL || '',
          preferences: {
            travelStyle: 'Balanced',
            currency: 'INR',
            theme: 'light',
            notifications: true
          },
          createdAt: serverTimestamp(),
          lastLoginAt: serverTimestamp()
        };
        await setDoc(userRef, newProfile, { merge: true });
        setUserProfile(newProfile);
        return newProfile;
      }
    } catch (err) {
      console.warn('Could not load user profile from Firestore:', err);
      // Fallback local profile from auth object
      const fallbackProfile = {
        uid: user.uid,
        email: user.email,
        displayName: user.displayName || 'Traveler',
        photoURL: user.photoURL || ''
      };
      setUserProfile(fallbackProfile);
      return fallbackProfile;
    }
  }, []);

  // Monitor auth state changes
  useEffect(() => {
    const unsubscribe = onAuthStateChanged(auth, async (user) => {
      if (user) {
        setCurrentUser(user);
        await fetchUserProfile(user);
      } else {
        setCurrentUser(null);
        setUserProfile(null);
      }
      setLoading(false);
    });

    return () => unsubscribe();
  }, [fetchUserProfile]);

  // Google Login
  const login = async () => {
    setLoading(true);
    try {
      const result = await signInWithPopup(auth, googleProvider);
      const user = result.user;
      setCurrentUser(user);

      // Get fresh ID token and notify backend
      const idToken = await user.getIdToken();
      try {
        await api.post('/auth/google', { idToken, token: idToken });
      } catch (backendErr) {
        // Backend sync warning (non-fatal for frontend auth)
        console.warn('Backend /api/auth/google verification note:', backendErr?.response?.data || backendErr.message);
      }

      await fetchUserProfile(user);
      return user;
    } catch (error) {
      console.error('Google Sign-In Error:', error);
      throw error;
    } finally {
      setLoading(false);
    }
  };

  // Sign out
  const logout = async () => {
    setLoading(true);
    try {
      await signOut(auth);
      setCurrentUser(null);
      setUserProfile(null);
    } catch (error) {
      console.error('Sign-Out Error:', error);
      throw error;
    } finally {
      setLoading(false);
    }
  };

  // Helper to obtain current Firebase ID token
  const getIdToken = useCallback(async (forceRefresh = false) => {
    if (auth.currentUser) {
      return await auth.currentUser.getIdToken(forceRefresh);
    }
    return null;
  }, []);

  const refreshProfile = useCallback(async () => {
    if (currentUser) {
      return await fetchUserProfile(currentUser);
    }
  }, [currentUser, fetchUserProfile]);

  const value = {
    currentUser,
    userProfile,
    loading,
    login,
    logout,
    getIdToken,
    refreshProfile,
    setUserProfile
  };

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
};

export default AuthContext;
