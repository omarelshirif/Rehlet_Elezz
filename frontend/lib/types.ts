// Shared TypeScript types mirroring the Django REST API contract.
import type { PricePeriod } from "@/components/PropertyPrice";

export interface Paginated<T> {
  count: number;
  total_pages: number;
  page_size: number;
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
  // The source's listing date; empty for older synced listings until it arrives.
  listed_at: string | null;
  main_image: string | null;
  is_active?: boolean;
  price_period: PricePeriod;
}

export interface PropertyImage {
  id: number;
  url: string;
}

export interface PropertyOwner {
  id: number;
  name: string;
  phone: string | null;
  email: string | null;
  customer_type: string;
}

// What anonymous visitors get from GET /properties/<id>/. Mirrors Django's
// PublicPropertyDetailSerializer: no owner, advertiser, commission or source link.
export interface PublicPropertyDetail extends PropertyListItem {
  description: string | null;
  street: string | null;
  location_url: string | null;
  livings: number | null;
  floor: string | null;
  features: string | null;
  license_number: string | null;
  plan_number: string | null;
  age: string | number | null;
  street_width: string | null;
  facade: string | null;
  status: string | null;
  images: PropertyImage[];
  contact_name: string | null;
  contact_phone: string | null;
}

export const INQUIRY_STATUS_LABELS = {
  new: "جديد",
  contacted: "تم التواصل",
  visited: "تمت المعاينة",
  closed: "تم البيع/الإيجار",
} as const;

export type InquiryStatus = keyof typeof INQUIRY_STATUS_LABELS;

export interface Inquiry {
  id: number;
  customer_name: string;
  customer_phone: string | null;
  property: number;
  property_title: string;
  message: string;
  status: InquiryStatus;
  created_at: string;
}

export interface PropertyDetail extends PropertyListItem {
  external_id: string | null;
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
  source_ended_at: string | null;
  manager: number | null;
  manager_name: string | null;
  staff_edited_fields: string[];
}

export interface Customer {
  id: number;
  name: string;
  phone: string | null;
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
  // When the customer asked; empty for older DealApp requests until it arrives.
  requested_at: string | null;
  is_serious: boolean;
  link: string | null;
  assigned_to: number | null;
  assigned_to_name: string | null;
  is_active: boolean;
}

export interface StaffMember {
  id: number;
  name: string;
}

export interface PropertyFilterOptions {
  districts: string[];
  property_types: string[];
}

export interface PropertyMatch {
  id: number;
  request: PropertyRequestItem;
  property: PropertyListItem;
  match_score: number;
  price_fit: string;
  area_fit: string;
  is_sent_to_customer: boolean;
  is_handled: boolean;
  created_at: string;
  whatsapp_link: string | null;
  property_images: PropertyImage[];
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
  total_matches: number;
  hidden_matches: number;
  matches: PropertyMatch[];
}

/** One value a list can be filtered by, and how many rows have it. */
export interface FilterOption {
  value: string;
  count: number;
}

export interface MatchFilterOptions {
  types: FilterOption[];
  categories: FilterOption[];
  cities: FilterOption[];
  districts: FilterOption[];
}

export interface EmployeeMatchesResponse {
  count: number;
  total_pages: number;
  page_size: number;
  next: string | null;
  previous: string | null;
  matches: (PropertyRequestItem & {
    total_matches: number;
    pending_matches: number;
    new_matches: number;
    best_match_score: number;
  })[];
  total_matches_found: number;
  filter_options: MatchFilterOptions;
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

export interface MyRequest {
  id: number;
  request_type: string;
  property_type: string;
  city: string;
  district: string;
  price_display: string | null;
  created_at: string;
  match_count: number;
}

export interface MyInquiry {
  id: number;
  property: number;
  property_title: string;
  property_active: boolean;
  message: string;
  status_label: string;
  created_at: string;
}
