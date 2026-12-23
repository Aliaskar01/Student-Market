export interface User {
  student_id: number;
  full_name: string;
  university_email: string;
  university: string;
  telegram_handle: string | null;
  phone_number: string | null;
  auth_provider: string;
  keycloak_sub?: string | null;
  email_verified?: boolean;
  role: string;
  is_active: boolean;
  created_at?: string | null;
}

export interface AuthConfig {
  provider: 'local' | 'keycloak' | string;
  allow_registration: boolean;
  require_email_verification?: boolean;
  smtp_mode?: 'mailpit' | 'smtp' | string;
  password_min_length: number;
  allowed_email_examples?: string[];
  keycloak: {
    url: string;
    realm: string;
    client_id: string;
    issuer: string;
  } | null;
}

export interface AuthResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface RegisterCodeResponse {
  status: string;
  email: string;
  expires_in_seconds: number;
  resend_cooldown_seconds: number;
  message: string;
}

export interface UserSession {
  session_id: number;
  auth_provider: string;
  user_agent: string | null;
  ip_address: string | null;
  created_at: string;
  last_used_at: string;
  expires_at: string;
  is_current: boolean;
}

export interface Category {
  category_id: number;
  name: string;
  slug?: string | null;
}

export interface ListingPhoto {
  photo_id: number;
  listing_id: number;
  image_reference: string;
  position: number;
}

export interface SellerPublicInfo {
  student_id: number;
  full_name: string;
  university: string;
}

export interface SellerContactInfo {
  university_email: string;
  telegram_handle: string | null;
  phone_number: string | null;
}

export interface Listing {
  listing_id: number;
  seller_id: number;
  category_id: number;
  category_name: string;
  title: string;
  description: string | null;
  price: number | string;
  usage_state: string | null;
  condition: string | null;
  status: string;
  created_at: string;
  updated_at: string;
  photos: ListingPhoto[];
  seller: SellerPublicInfo;
  is_favorited: boolean;
}

export interface ListingDetail extends Listing {
  seller_contact: SellerContactInfo | null;
  contact_requires_auth: boolean;
}

export interface ChatParticipant {
  student_id: number;
  full_name: string;
  university: string;
}

export interface ChatListingSummary {
  listing_id: number;
  title: string;
  price: number | string;
  image_url: string | null;
  status: string;
}

export interface ChatStartResponse {
  conversation_id: number;
  other_user: ChatParticipant;
  listing: ChatListingSummary | null;
}

export interface ChatMessage {
  message_id: number;
  conversation_id: number;
  sender_id: number;
  listing_id: number | null;
  content: string;
  is_read: boolean;
  created_at: string;
  listing: ChatListingSummary | null;
}

export interface ChatConversationSummary {
  conversation_id: number;
  other_user: ChatParticipant;
  last_message_content: string | null;
  last_message_sender_id: number | null;
  last_message_at: string | null;
  unread_count: number;
  latest_listing: ChatListingSummary | null;
  updated_at: string;
}

export interface ChatUnreadCountResponse {
  unread_count: number;
}
