import api from "./api";

export interface BookingClinicService {
  id: number;
  name: string;
  description?: string | null;
  category: string;
  duration_minutes: number;
  price: string | number;
  currency: string;
}

export const listBookingServices = (): Promise<BookingClinicService[]> =>
  api.get<BookingClinicService[]>("/clinic-services/booking-options").then((response) => response.data);
