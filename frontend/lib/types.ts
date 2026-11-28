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

// Mirrors Django's PropertySerializer. A source often leaves a listing's kind, place, price or
// area unsaid, and the API sends null for each of those.
export interface PropertyListItem {
  id: number;
  title: string;
  property_type: string | null;
  property_category: string | null;
  purpose: string | null;
  price_display: string | null;
  area: string | number | null;
  city: string | null;
  district: string | null;
  region: string | null;
  rooms: number | null;
  bathrooms: number | null;
  is_agency_property: boolean;
  created_at: string;
  // The source's listing date; empty for older synced listings until it arrives.
  listed_at: string | null;
  main_image: string | null;
  is_active?: boolean;
  price_period: PricePeriod;
  // A public ad, an owner's listing or a broker's listing on DealApp's marketplace.
  listing_kind: "ad" | "owner" | "broker";
  // A broker's listing: their share of the commission to whoever closes, in percent.
  commission_share: number | null;
  // Told on the visitors' lists only: a listing can be there for its video alone.
  has_video?: boolean;
  // Told on the visitors' lists only: the photos a visitor would see on the listing's page.
  photo_count?: number;
}

export interface PropertyImage {
  id: number;
  url: string;
}

// A photo in the employee's photo editor. Mirrors Django's StaffPropertyImageSerializer.
export interface StaffPropertyImage extends PropertyImage {
  // What the check for an advertiser's name, number or logo on the photo found: not checked
  // yet, nothing on it, taken off a copy, hidden as an advert, an employee chose the original,
  // or the file couldn't be read.
  clean_status: "" | "clean" | "cleaned" | "ad" | "kept" | "failed";
  /** The file as it came, whatever was done to the copy that is shown. */
  original_url: string;
}

export interface PropertyVideo {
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
// PublicPropertyDetailSerializer: no owner, advertiser, commission or source link, and none of
// what only the lists work out (the main photo, the kind of listing, whether it has a video).
export interface PublicPropertyDetail
  extends Omit<
    PropertyListItem,
    "main_image" | "is_active" | "listing_kind" | "commission_share" | "has_video" | "photo_count"
  > {
  description: string | null;
  street: string | null;
  location_url: string | null;
  livings: number | null;
  floor: string | null;
  features: string | null;
  license_number: string | null;
  plan_number: string | null;
  age: string | null;
  /** In metres. */
  street_width: number | null;
  facade: string | null;
  status: string | null;
  images: PropertyImage[];
  videos: PropertyVideo[];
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
  /** The customer's id, for the link to their page. */
  customer: number;
  customer_name: string;
  customer_phone: string | null;
  property: number;
  property_title: string;
  message: string;
  status: InquiryStatus;
  created_at: string;
}

/** What was read about a listing's district from the Authority's services behind a login. */
export interface DistrictMarket {
  district: string;
  /** The licensed adverts now up in the district across the whole market. */
  supply: { ads: number; top: string } | null;
  /** The district's newest recorded sale deals, the listing's own kind of unit first. */
  recent: { unit_type: string; value: number; per_metre: number; area: number }[];
}

export interface PropertyDetail extends PropertyListItem {
  /** Only on the employee's page of a listing for sale. */
  market?: MarketPrice | null;
  /** Only on the employee's page, and null when nothing was read about the district. */
  district_market?: DistrictMarket | null;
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
  /** Every photo, hidden adverts too; only on the employee's own detail endpoint. */
  editable_images?: StaffPropertyImage[];
  videos?: PropertyVideo[];
  source_ended_at: string | null;
  manager: number | null;
  manager_name: string | null;
  staff_edited_fields: string[];
  /** Where the listing was pulled from, in the staff's word for it; only on the employee's own detail endpoint. */
  source?: string;
  /** The listing this one repeats: the same advert from another source, which is the one shown. */
  duplicate_of?: number | null;
  /** The same advert as pulled from other sources. */
  same_advert?: SameAdvert[];
  /** Visitors' questions about this listing, newest first; only on the employee's own detail endpoint. */
  inquiries_count?: number;
  inquiries?: PropertyInquiry[];
}

/** A visitor's inquiry as its own listing's page gets it: the listing is the page's. */
export type PropertyInquiry = Omit<Inquiry, "property" | "property_title">;

/** A row of the staff's list of listings, with where the work on it stands. Each of these is
 *  absent when the API answering is older than the field. */
export interface EmployeePropertyRow extends PropertyListItem {
  manager?: number | null;
  manager_name?: string | null;
  advertiser_name?: string | null;
  /** Where it was pulled from, in the staff's word for it. */
  source?: string;
  /** Every photo it has, and how many of them are hidden as adverts. */
  image_count?: number;
  advert_image_count?: number;
  /** Open requests it fits. */
  open_requests?: number;
  /** The listing it repeats, when it is another source's copy of one advert. */
  duplicate_of?: number | null;
}

export interface SameAdvert {
  id: number;
  source: string;
  link: string | null;
  is_active: boolean;
  /** The copy visitors and the match lists show. */
  is_shown: boolean;
}

export interface Customer {
  id: number;
  /** The id their source gave them; empty for a customer who came to the agency directly. */
  external_id?: string | null;
  name: string;
  phone: string | null;
  email: string | null;
  customer_type: string;
  /** What they signed up on DealApp as; empty until the source says. */
  identity?: CustomerIdentity | "";
  requests_count?: number;
  /** Only on the list of customers: when they were added, and their newest request. */
  created_at?: string | null;
  last_request_at?: string | null;
}

export type CustomerIdentity = "owner" | "seeker" | "broker";

/** Another name the same number came with. */
export interface CustomerOtherName {
  id: number;
  name: string;
  source: string;
  source_label: string;
  first_seen_at: string;
  last_seen_at: string;
}

/** One of the customer's requests, on the customer's page. */
export interface CustomerRequest {
  id: number;
  title: string | null;
  request_type: string;
  property_type: string;
  property_category: string;
  purpose: string;
  area: string | null;
  city: string;
  district: string;
  price_display: string | null;
  created_at: string;
  requested_at: string | null;
  is_serious: boolean;
  link: string | null;
  is_agency_request: boolean;
  is_active: boolean;
  hidden_by_staff: boolean;
  source_ended_at: string | null;
  assigned_to_name: string | null;
  staff_notes: string;
  /** Listings that fit it now, and how many were sent to the customer. */
  visible_matches: number;
  sent_matches: number;
}

/** A listing that was sent to the customer, and for which of their requests. */
export interface CustomerSentMatch {
  id: number;
  request: number;
  property: number;
  property_title: string;
  property_price: string | null;
  property_district: string | null;
  match_score: number;
  sent_at: string | null;
  sent_by_name: string | null;
  is_handled: boolean;
}

/** Everything on file about one customer: GET /employee/customers/<id>/. */
export interface CustomerFile {
  id: number;
  external_id: string | null;
  name: string;
  phone: string | null;
  email: string | null;
  customer_type: string;
  customer_type_label: string;
  identity: CustomerIdentity | "";
  created_at: string | null;
  /** When DealApp handed the number over; empty for a number that was typed in. */
  phone_pulled_at: string | null;
  other_names: CustomerOtherName[];
  requests: CustomerRequest[];
  offered_properties: PropertyListItem[];
  purchased_properties: PropertyListItem[];
  inquiries: Inquiry[];
  sent_matches: CustomerSentMatch[];
  /** Another source's account of the same person, whose number this one is reached on. */
  same_as?: { id: number; name: string; phone: string | null } | null;
  staff_names: string[];
  last_activity_at: string | null;
  counts: {
    requests: number;
    active_requests: number;
    offered_properties: number;
    purchased_properties: number;
    inquiries: number;
    sent_matches: number;
    open_matches: number;
  };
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
  /** What the customer wrote with the request at its source. */
  customer_note?: string;
  /** The least the customer wants, from their note or the staff; null when nobody said. */
  min_rooms?: number | null;
  min_bathrooms?: number | null;
  min_livings?: number | null;
  prefers_new?: boolean | null;
  link: string | null;
  assigned_to: number | null;
  assigned_to_name: string | null;
  is_active: boolean;
  /** What the staff learned talking to the customer. */
  staff_notes?: string;
  /** Staff deleted it, or it ended at its source and when; absent from an older API. */
  hidden_by_staff?: boolean;
  source_ended_at?: string | null;
  /** Why no listing can ever fit it, in a few words; null when one can. */
  unmatchable_reason?: string | null;
  /** Only on the staff's list of requests: listings that fit it now (public ads, owners',
   *  brokers'), how many were sent to the customer, and whether staff wrote notes. */
  visible_matches?: number;
  owner_matches?: number;
  broker_matches?: number;
  sent_matches?: number;
  has_staff_notes?: boolean;
}

/** What the request forms list in their menus: GET /employee/request-options/. */
export interface RequestFormOptions {
  /** The types our listings have, most common first. */
  property_types: string[];
  cities: { name: string; region: string }[];
  regions: string[];
  /** The districts our listings have, by city. */
  districts: Record<string, string[]>;
  /** The same types under their broad kinds, most listed first; absent from an older API. */
  type_categories?: { value: string; types: string[] }[];
}

export interface StaffMember {
  id: number;
  name: string;
}

/** What the list of customers can be filtered by, with how many customers have each value. */
export interface CustomerFilterChoices {
  identities: FilterOption[];
  sources: FilterOption[];
  customer_types: FilterOption[];
  phones: FilterOption[];
}

/** What a list of listings can be filtered by, with how many listings have each value. */
export interface PropertyFilterChoices {
  purposes: FilterOption[];
  types: FilterOption[];
  cities: FilterOption[];
  districts: FilterOption[];
  /** The broad kinds of property, each with the types listings give it; absent from an older API. */
  categories?: PropertyCategoryOption[];
}

/** One broad kind ("فلل وقصور") with how many listings it has, and the same for each of its types. */
export interface PropertyCategoryOption extends FilterOption {
  types: FilterOption[];
}

/** What GET /properties/<id>/ answers with 410 for a listing whose advert ended. */
export interface EndedListing {
  ended: true;
  city: string;
  district: string;
  property_type: string;
  purpose: string;
}

export interface PropertyFilterOptions {
  filter_options?: PropertyFilterChoices;
  districts: string[];
  property_types: string[];
}

/** A listing beside its own kind of unit in its district, for employees: a sale against the
 *  deals the Real Estate General Authority recorded, a rent against the platform's own
 *  listings for rent. */
export interface MarketPrice {
  /** What it is compared with: recorded deals (a sale), the Ejar network's contracts (a
   *  rent), or the listings now up (a district with too few contracts for a rent, or too few
   *  deals for a sale). */
  basis: "deals" | "contracts" | "listings";
  /** What the figures are for: one square metre (a sale) or a year's rent. */
  measure: "metre" | "year";
  /** SAR across what it is compared with. */
  average: number;
  /** SAR this listing asks, in the same measure. */
  asking: number;
  /** The asking figure against the average, in percent: positive is above it. */
  difference: number;
  verdict: "above" | "below" | "near";
  /** How many deals, contracts or listings the average rests on. */
  deals: number;
  /** When the deals were made, in words: "السنة المنتهية بالربع الثالث 2026"; empty for a rent. */
  period: string;
  district: string;
  /** What it is compared with, in words: "الفلل". */
  kind: string;
}

/** One kind of unit in one district over the newest year of deals. */
export interface ValuationFigure {
  /** SAR per square metre. */
  average: number;
  deals: number;
  /** False when the deals are too few for the average to say much. */
  enough: boolean;
  /** The average against the year before, in percent; null when either year has too few deals. */
  change: number | null;
}

/** What the platform's own listings for sale ask for one kind of unit in one district. */
export interface AskingFigure {
  /** SAR per square metre, the far ones left out. */
  average: number;
  listings: number;
  /** False when the listings are too few for the average to say much. */
  enough: boolean;
}

export interface ValuationDistrict {
  city: string;
  district: string;
  /** Deals of every kind over the newest year; 0 when the Authority has nothing on it. */
  deals: number;
  /** Listings of every kind counted in `asking`. */
  listings: number;
  /** The Authority's deals, by its own name for the kind of unit; a kind with none is absent. */
  figures: Record<string, ValuationFigure | undefined>;
  /** The platform's own listings, by the same names. */
  asking: Record<string, AskingFigure | undefined>;
  /** The licensed adverts now up in the district across the whole market, and the kind of
   *  unit most advertised; null when not read. Absent on the rent rows. */
  supply?: { ads: number; top: string } | null;
  /** The district's newest recorded sale deals, newest first; empty when not read. */
  recent?: { unit_type: string; value: number; per_metre: number; area: number }[];
}

/** A figure about a city as a whole with how far it moved from the period before. */
export interface MarketPoint {
  value: number;
  /** In percent; null when the platform gives none. */
  change: number | null;
  /** In words: "الربع الثالث 2026", "سبتمبر 2026". */
  period: string;
}

/** A city as a whole, as the Authority's indicators platform has it. */
export interface CityMarket {
  city: string;
  /** SAR per square metre in sale deals, by kind of unit. */
  sale: { label: string; average: number; deals: number; change: number | null; period: string }[];
  rental_indices: (MarketPoint & { label: string })[];
  rent_to_income: MarketPoint | null;
  rental_increase: MarketPoint | null;
}

/** The valuation page's two references: the Real Estate General Authority's deals and the
 *  platform's own listings, district by district. */
export interface ValuationReferenceData {
  /** Empty before the Authority's figures are first pulled. */
  cities: { city: string; period: string; previous_period: string }[];
  kinds: { unit_type: string; label: string }[];
  updated_at: string | null;
  min_deals: number;
  min_listings: number;
  districts: ValuationDistrict[];
  /** The chosen cities as a whole; empty before the first pull. */
  market: CityMarket[];
  /** Homes for rent, a year's rent: `figures` from the Ejar network's contracts (`deals` the
   *  contracts), `asking` from the listings. `period` is the contracts' year in words and
   *  null before they are first read. */
  rent: {
    kinds: { unit_type: string; label: string }[];
    period: string | null;
    updated_at: string | null;
    districts: ValuationDistrict[];
  };
}

export interface PropertyMatch {
  id: number;
  request: PropertyRequestItem;
  property: PropertyListItem;
  match_score: number;
  price_fit: string;
  area_fit: string;
  is_sent_to_customer: boolean;
  /** When an employee said the message went out, and who; empty for older sends. */
  sent_at: string | null;
  sent_by_name: string | null;
  is_handled: boolean;
  created_at: string;
  whatsapp_link: string | null;
  property_images: PropertyImage[];
  property_videos?: PropertyVideo[];
  market?: MarketPrice | null;
}

/** One open request a listing fits, on the listing's own page. */
export interface PropertyRequestMatch {
  id: number;
  request: PropertyRequestItem;
  match_score: number;
  price_fit: string;
  area_fit: string;
  is_sent_to_customer: boolean;
  /** When an employee said the message went out, and who; empty for older sends. */
  sent_at: string | null;
  sent_by_name: string | null;
  is_handled: boolean;
  created_at: string;
  whatsapp_link: string | null;
}

export interface PropertyMatchesResponse {
  total: number;
  sent: number;
  matches: PropertyRequestMatch[];
}

export interface DashboardStats {
  total_customers_count: number;
  customers_with_phone_count: number;
  /** Ours as visitors see them under «عقاراتنا». */
  agency_properties_count: number;
  /** Ours as the staff tab lists them, shown to visitors or not; absent from an older API. */
  agency_listings_count?: number;
  customer_properties_count: number;
  /** customer_properties_count split by the page an employee finds them on. */
  listings_by_kind: { ad: number; owner: number; broker: number };
  smart_matches_count: number;
  total_requests_count: number;
  serious_requests_count: number;
  /** Customer numbers DealApp handed over in the last 24 hours, against the daily limit. */
  phone_pulls: { used: number; limit: number };
  today: string;
}

export interface RequestMatchesResponse {
  property_request: PropertyRequestItem;
  /** How many of the matches are our own listings; they come first. */
  our_matches?: number;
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
  identities?: FilterOption[];
  /** How many of the list's requests are our own, not read off a source. */
  own_requests?: number;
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
    /** Listings sent to the customer for this request, from any of the three match lists. */
    sent_matches: number;
    /** Of its matches, how many are our own listings. */
    our_matches?: number;
    /** Every request this customer ever made, this one included. */
    customer_requests?: number;
  })[];
  total_matches_found: number;
  filter_options: MatchFilterOptions;
  /** Requests one of our own listings fits, with the other filters on; 0 off the main list. */
  our_requests?: number;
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
