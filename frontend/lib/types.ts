// Shared TypeScript types mirroring the Django REST API contract.

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface PropertyListItem {
  id: number;
  title: string;
  property_type: string;
  property_category: string;
  purpose: string;
  price_display: string;
  area: string | number;
  city: string;
  district: string;
  region: string;
  rooms: number | null;
  bathrooms: number | null;
  is_agency_property: boolean;
  created_at: string;
  main_image: string | null;
}

export interface PropertyImage {
  id: number;
  url: string;
}

export interface PropertyOwner {
  id: number;
  name: string;
  phone: string;
  email: string | null;
  customer_type: string;
}

export interface PropertyDetail extends PropertyListItem {
  description: string | null;
  address: string | null;
  street: string | null;
  location_url: string | null;
  livings: number | null;
  floor: string | null;
  features: string | null;
  license_number: string | null;
  plan_number: string | null;
  owner: PropertyOwner | null;
  agent_name: string | null;
  agent_phone: string | null;
  age: string | number | null;
  street_width: string | null;
  facade: string | null;
  advertiser_type: string | null;
  status: string | null;
  advertiser_name: string | null;
  advertiser_phone: string | null;
  link: string | null;
  images: PropertyImage[];
}

export interface Customer {
  id: number;
  name: string;
  phone: string;
  email: string | null;
  customer_type: string;
  requests_count?: number;
}

export interface PropertyRequestItem {
  id: number;
  request_type: string;
  property_type: string;
  external_id: string | null;
  title: string | null;
  customer: Customer;
  property_category: string;
  purpose: string;
  area: string | number | null;
  region: string;
  city: string;
  district: string;
  is_agency_request: boolean;
  price_display: string;
  min_price: number | string | null;
  max_price: number | string | null;
  created_at: string;
  link: string | null;
}

export interface PropertyMatch {
  id: number;
  request: PropertyRequestItem;
  property: PropertyListItem;
  match_score: number;
  is_sent_to_customer: boolean;
  is_handled: boolean;
  created_at: string;
  whatsapp_link: string;
}

export interface DashboardStats {
  total_customers_count: number;
  agency_properties_count: number;
  customer_properties_count: number;
  smart_matches_count: number;
  total_requests_count: number;
  today: string;
}

export interface RequestMatchesResponse {
  property_request: PropertyRequestItem;
  matches: PropertyMatch[];
}

export interface EmployeeMatchesResponse {
  matches: (PropertyRequestItem & { total_matches: number })[];
  total_matches_found: number;
}

export interface AuthResponse {
  username: string;
  is_staff: boolean;
}

export const PROPERTY_TYPE_CHOICES = [
  "أراضي",
  "فلل وقصور",
  "شقق وغرف",
  "دور",
  "عمائر وأبراج",
  "محلات ومعارض",
  "شاليهات واستراحات",
  "مزارع وأحواش",
  "تجارية وخدمية",
  "صناعية ولوجستية",
] as const;

export const REQUEST_TYPE_CHOICES = [
  { value: "شراء", label: "شراء" },
  { value: "إيجار", label: "إيجار" },
] as const;
