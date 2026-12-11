import {
  Plane,
  Hotel,
  Train,
  Bus,
  Car,
  Ticket,
} from 'lucide-react';

export const BOOKING_CATEGORIES = [
  {
    id: 'flight',
    label: 'Flights',
    shortLabel: 'Flight',
    description: 'Search airlines & record flight PNRs',
    icon: Plane,
    color: '#5145cd',
    bg: '#eef2ff',
  },
  {
    id: 'hotel',
    label: 'Hotels',
    shortLabel: 'Hotel',
    description: 'Discover stays & track check-in details',
    icon: Hotel,
    color: '#0d9488',
    bg: '#f0fdfa',
  },
  {
    id: 'train',
    label: 'Trains',
    shortLabel: 'Train',
    description: 'Indian Railways / IRCTC search & PNRs',
    icon: Train,
    color: '#2563eb',
    bg: '#eff6ff',
  },
  {
    id: 'bus',
    label: 'Buses',
    shortLabel: 'Bus',
    description: 'State RTCs (APSRTC) & intercity operators',
    icon: Bus,
    color: '#d97706',
    bg: '#fffbeb',
  },
  {
    id: 'cab',
    label: 'Cabs',
    shortLabel: 'Cab',
    description: 'Airport transfers, local cabs & routes',
    icon: Car,
    color: '#7c3aed',
    bg: '#f5f3ff',
  },
  {
    id: 'experience',
    label: 'Experiences',
    shortLabel: 'Experience',
    description: 'Attractions, museums, temples & tours',
    icon: Ticket,
    color: '#db2777',
    bg: '#fdf2f8',
  },
];

export const CATEGORY_MAP = Object.fromEntries(
  BOOKING_CATEGORIES.map((c) => [c.id, c])
);

export const STATUS_OPTIONS = [
  { value: 'planned', label: 'Planned', badgeClass: 'badge-neutral' },
  { value: 'pending_confirmation', label: 'Pending confirmation', badgeClass: 'badge-warning' },
  { value: 'confirmed', label: 'Confirmed', badgeClass: 'badge-success' },
  { value: 'completed', label: 'Completed', badgeClass: 'badge-primary' },
  { value: 'cancelled', label: 'Cancelled', badgeClass: 'badge-danger' },
];

export const STATUS_MAP = Object.fromEntries(
  STATUS_OPTIONS.map((s) => [s.value, s])
);

export const CONFIRMATION_SOURCE_LABELS = {
  user_recorded: 'User recorded',
  provider_verified: 'Provider verified',
  not_verified: 'Not verified',
};

export const formatINR = (amount) => {
  const num = Number(amount || 0);
  return `₹${num.toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;
};

export const getRecommendedCategoriesForTrip = (trip) => {
  if (!trip) return ['train', 'hotel', 'cab', 'experience'];
  const transport = String(trip.transport || '').toLowerCase();
  const recs = new Set();

  if (transport.includes('flight') || transport.includes('air')) recs.add('flight');
  else if (transport.includes('train') || transport.includes('rail')) recs.add('train');
  else if (transport.includes('bus')) recs.add('bus');
  else if (transport.includes('car') || transport.includes('cab')) recs.add('cab');
  else {
    recs.add('train');
    recs.add('flight');
  }

  recs.add('hotel');
  recs.add('cab');
  recs.add('experience');
  return Array.from(recs);
};

export const buildInitialSearchState = (trip = null) => {
  const origin = trip?.origin || '';
  const destination = trip?.destination || '';
  const startDate = trip?.start_date || trip?.startDate || '';
  const endDate = trip?.end_date || trip?.endDate || '';
  const travelers = Number(trip?.travelers || 2);
  const nights =
    startDate && endDate
      ? Math.max(1, Math.round((Date.parse(endDate) - Date.parse(startDate)) / 86400000))
      : 2;
  const budget = Number(trip?.budget || trip?.total_budget || 0);
  const estNightly = budget > 0 ? Math.max(1000, Math.round((budget * 0.35) / nights)) : 2500;

  return {
    flight: {
      origin,
      destination,
      departureDate: startDate,
      returnDate: endDate,
      passengers: travelers,
      travelClass: 'Economy',
      tripType: endDate ? 'round_trip' : 'one_way',
    },
    train: {
      origin,
      destination,
      journeyDate: startDate,
      travelClass: '3A',
      passengers: travelers,
    },
    bus: {
      origin,
      destination,
      journeyDate: startDate,
      passengers: travelers,
      busPreference: 'AC Sleeper',
    },
    hotel: {
      destination,
      checkIn: startDate,
      checkOut: endDate,
      guests: travelers,
      rooms: Math.max(1, Math.ceil(travelers / 2)),
      budgetPerNight: estNightly,
      preference: 'Hotel',
    },
    cab: {
      pickup: origin || destination,
      dropoff: destination,
      journeyDate: startDate,
      pickupTime: '09:00',
      passengers: travelers,
      vehiclePreference: 'Sedan',
    },
    experience: {
      destination,
      visitDate: startDate,
      category: 'Attractions',
      guests: travelers,
      interests: Array.isArray(trip?.interests) ? trip.interests : [],
    },
  };
};

const REDBUS_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export const buildRedbusUrl = (origin = '', destination = '', journeyDate = '', busPreference = 'Any') => {
  const fromCity = String(origin || '').split(',')[0].trim();
  const toCity = String(destination || '').split(',')[0].trim();
  if (!fromCity || !toCity) return 'https://www.redbus.in/';

  const fromSlug = fromCity.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'source';
  const toSlug = toCity.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'destination';

  const pref = String(busPreference || '').toLowerCase();
  const busType =
    pref.includes('non-ac') || pref.includes('non ac')
      ? 'Non-A/C'
      : pref.includes('ac') || pref.includes('volvo') || pref.includes('multi-axle')
        ? 'A/C'
        : 'Any';

  const params = new URLSearchParams({
    fromCityName: fromCity,
    toCityName: toCity,
  });
  if (journeyDate && /^\d{4}-\d{2}-\d{2}/.test(journeyDate)) {
    const [y, m, d] = journeyDate.slice(0, 10).split('-').map(Number);
    if (y && m >= 1 && m <= 12 && d >= 1 && d <= 31) {
      params.append('onward', `${String(d).padStart(2, '0')}-${REDBUS_MONTHS[m - 1]}-${y}`);
    }
  }
  params.append('srcCountry', 'IND');
  params.append('destCountry', 'IND');
  params.append('opId', '0');
  params.append('busType', busType);

  return `https://www.redbus.in/bus-tickets/${fromSlug}-to-${toSlug}?${params.toString()}`;
};

export const buildProviderLinks = (category, formState) => {
  const f = formState || {};
  const enc = (v) => encodeURIComponent(String(v || '').trim());

  switch (category) {
    case 'flight': {
      const q = `flights from ${f.origin || ''} to ${f.destination || ''} ${f.departureDate || ''}`.trim();
      return [
        { label: 'Google Flights', url: `https://www.google.com/travel/flights?q=${enc(q)}` },
        { label: 'Air India', url: 'https://www.airindia.com/' },
        { label: 'IndiGo', url: 'https://www.goindigo.in/' },
        { label: 'Skyscanner', url: `https://www.skyscanner.co.in/transport/flights/?q=${enc(q)}` },
      ];
    }
    case 'train':
      return [
        { label: 'IRCTC Official Website', url: 'https://www.irctc.co.in/nget/train-search' },
        { label: 'Indian Railways NTES', url: 'https://enquiry.indianrail.gov.in/' },
      ];
    case 'bus': {
      return [
        { label: 'Book on redBus', url: buildRedbusUrl(f.origin, f.destination, f.journeyDate, f.busPreference) },
        { label: 'APSRTC Official', url: 'https://www.apsrtconline.in/' },
        { label: 'TSRTC Official', url: 'https://www.tgsrtcbus.in/' },
        { label: 'AbhiBus', url: 'https://www.abhibus.com/' },
      ];
    }
    case 'hotel': {
      const q = `${f.preference || 'hotels'} in ${f.destination || 'India'} ${f.checkIn || ''}`.trim();
      return [
        { label: 'Google Hotels', url: `https://www.google.com/travel/hotels/${enc(f.destination || 'India')}?q=${enc(q)}` },
        { label: 'Google Maps Hotels', url: `https://www.google.com/maps/search/?api=1&query=${enc(`hotels in ${f.destination || ''}`)}` },
        { label: 'Booking.com', url: `https://www.booking.com/searchresults.html?ss=${enc(f.destination || '')}` },
      ];
    }
    case 'cab': {
      const origin = f.pickup || '';
      const dest = f.dropoff || '';
      const uberParams = new URLSearchParams({ action: 'setPickup' });
      if (!origin.trim() || origin.trim().toLowerCase() === 'current location') {
        uberParams.append('pickup', 'my_location');
      } else {
        uberParams.append('pickup[formatted_address]', origin.trim());
        uberParams.append('pickup[nickname]', origin.split(',')[0].trim());
      }
      if (dest.trim()) {
        uberParams.append('dropoff[formatted_address]', dest.trim());
        uberParams.append('dropoff[nickname]', dest.split(',')[0].trim());
      }
      return [
        { label: 'Book on Uber App / Web', url: `https://m.uber.com/ul/?${uberParams.toString()}` },
        { label: 'Google Maps Directions', url: `https://www.google.com/maps/dir/?api=1&origin=${enc(origin)}&destination=${enc(dest)}&travelmode=driving` },
        { label: 'Ola Cabs', url: 'https://www.olacabs.com/' },
      ];
    }
    case 'experience': {
      const q = `${f.category || 'attractions'} in ${f.destination || 'India'}`.trim();
      return [
        { label: 'Google Maps Search', url: `https://www.google.com/maps/search/?api=1&query=${enc(q)}` },
        { label: 'ASI Heritage Tickets', url: 'https://asi.payumoney.com/' },
        { label: 'Explore Experiences', url: `https://www.google.com/search?q=${enc(`${q} official tickets`)}` },
      ];
    }
    default:
      return [];
  }
};

export const buildReservationPrefill = (category, searchState, tripId = '', extra = {}) => {
  const s = searchState?.[category] || {};
  const links = buildProviderLinks(category, s);
  const defaultUrl = extra.external_url || links[0]?.url || '';

  switch (category) {
    case 'flight':
      return {
        booking_type: 'flight',
        trip_id: tripId,
        title: extra.title || (s.origin && s.destination ? `Flight: ${s.origin} → ${s.destination}` : 'Flight Reservation'),
        provider_name: extra.provider_name || '',
        origin: s.origin || '',
        destination: s.destination || '',
        start_date: s.departureDate || '',
        end_date: s.tripType === 'round_trip' ? s.returnDate || '' : '',
        passenger_count: Number(s.passengers || 1),
        amount: 0,
        currency: 'INR',
        status: 'planned',
        confirmation_source: 'not_verified',
        external_url: defaultUrl,
        details: {
          airline_name: '',
          flight_number: '',
          trip_type: s.tripType || 'one_way',
          travel_class: s.travelClass || 'Economy',
          departure_time: '',
          arrival_time: '',
        },
        notes: '',
      };
    case 'train':
      return {
        booking_type: 'train',
        trip_id: tripId,
        title: extra.title || (s.origin && s.destination ? `Train: ${s.origin} → ${s.destination}` : 'Indian Railways Reservation'),
        provider_name: 'IRCTC / Indian Railways',
        origin: s.origin || '',
        destination: s.destination || '',
        start_date: s.journeyDate || '',
        end_date: '',
        passenger_count: Number(s.passengers || 1),
        amount: 0,
        currency: 'INR',
        status: 'planned',
        confirmation_source: 'not_verified',
        external_url: 'https://www.irctc.co.in/nget/train-search',
        details: {
          train_name: '',
          train_number: '',
          boarding_station: s.origin || '',
          destination_station: s.destination || '',
          travel_class: s.travelClass || '3A',
          coach_seat: '',
          departure_time: '',
          arrival_time: '',
        },
        notes: '',
      };
    case 'bus':
      return {
        booking_type: 'bus',
        trip_id: tripId,
        title: extra.title || (s.origin && s.destination ? `Bus: ${s.origin} → ${s.destination}` : 'Bus Reservation'),
        provider_name: extra.provider_name || '',
        origin: s.origin || '',
        destination: s.destination || '',
        start_date: s.journeyDate || '',
        end_date: '',
        passenger_count: Number(s.passengers || 1),
        amount: 0,
        currency: 'INR',
        status: 'planned',
        confirmation_source: 'not_verified',
        external_url: defaultUrl,
        details: {
          bus_operator: '',
          boarding_location: s.origin || '',
          dropping_location: s.destination || '',
          departure_time: '',
          arrival_time: '',
          seat_details: '',
          bus_preference: s.busPreference || 'AC Sleeper',
        },
        notes: '',
      };
    case 'hotel':
      return {
        booking_type: 'hotel',
        trip_id: tripId,
        title: extra.title || (s.destination ? `Stay in ${s.destination}` : 'Hotel Reservation'),
        provider_name: extra.provider_name || '',
        origin: '',
        destination: s.destination || '',
        start_date: s.checkIn || '',
        end_date: s.checkOut || '',
        passenger_count: Number(s.guests || 1),
        amount: 0,
        currency: 'INR',
        status: 'planned',
        confirmation_source: 'not_verified',
        external_url: defaultUrl,
        details: {
          hotel_name: extra.hotel_name || '',
          address: extra.address || '',
          rooms: Number(s.rooms || 1),
          guests: Number(s.guests || 1),
          accommodation_type: s.preference || 'Hotel',
          budget_per_night: Number(s.budgetPerNight || 0),
        },
        notes: '',
      };
    case 'cab':
      return {
        booking_type: 'cab',
        trip_id: tripId,
        title: extra.title || (s.pickup && s.dropoff ? `Cab: ${s.pickup} → ${s.dropoff}` : 'Cab / Local Transfer'),
        provider_name: extra.provider_name || '',
        origin: s.pickup || '',
        destination: s.dropoff || '',
        start_date: s.journeyDate || '',
        end_date: '',
        passenger_count: Number(s.passengers || 1),
        amount: 0,
        currency: 'INR',
        status: 'planned',
        confirmation_source: 'not_verified',
        external_url: defaultUrl,
        details: {
          pickup_location: s.pickup || '',
          drop_location: s.dropoff || '',
          pickup_time: s.pickupTime || '',
          vehicle_preference: s.vehiclePreference || 'Sedan',
        },
        notes: '',
      };
    case 'experience':
    default:
      return {
        booking_type: 'experience',
        trip_id: tripId,
        title: extra.title || (s.destination ? `${s.category || 'Attraction'} in ${s.destination}` : 'Experience Ticket'),
        provider_name: extra.provider_name || '',
        origin: '',
        destination: s.destination || '',
        start_date: s.visitDate || '',
        end_date: '',
        passenger_count: Number(s.guests || 1),
        amount: 0,
        currency: 'INR',
        status: 'planned',
        confirmation_source: 'not_verified',
        external_url: defaultUrl,
        details: {
          experience_category: s.category || 'Attractions',
          venue_name: extra.venue_name || '',
          address: extra.address || '',
          entry_time: '',
          opening_hours_note: extra.opening_hours_note || 'Verify opening hours and fees with official site',
        },
        notes: '',
      };
  }
};
