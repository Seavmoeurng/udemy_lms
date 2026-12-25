export type UserRole = "STUDENT" | "INSTRUCTOR" | "ADMIN";
export type CourseLevel = "BEG" | "INT" | "ADV";
export type CourseStatus = "DRAFT" | "REV" | "PUB";
export type LectureContentType = "VID" | "ART" | "QUIZ";

export interface ProblemDetails {
  type: string;
  title: string;
  status: number;
  detail: string;
  instance: string;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  headline: string | null;
  bio: string | null;
  avatar_url: string | null;
  created_at: string;
}

export interface AuthResponse {
  user: User;
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface CategorySummary {
  id: string;
  name: string;
  slug: string;
  parent_id: string | null;
}

export interface CategoryNode extends CategorySummary {
  children: CategoryNode[];
}

export interface InstructorInfo {
  id: string;
  full_name: string;
  headline: string | null;
  avatar_url: string | null;
  role: string;
}

export interface Lecture {
  id: string;
  section_id: string;
  title: string;
  content_type: LectureContentType;
  article_content: string | null;
  media_id: string | null;
  video_hls_url: string | null;
  duration_sec: number;
  is_free_preview: boolean;
  sort_order: number;
}

export interface Section {
  id: string;
  course_id: string;
  title: string;
  sort_order: number;
  lectures: Lecture[];
}

export interface CourseListItem {
  id: string;
  instructor_id: string;
  instructor_name: string | null;
  category_id: string;
  category: CategorySummary | null;
  title: string;
  slug: string;
  subtitle: string;
  language: string;
  price: number;
  level: CourseLevel;
  status: CourseStatus;
  thumbnail_url: string | null;
  avg_rating: number;
  total_students: number;
  created_at: string;
}

export interface PaginatedCourses {
  items: CourseListItem[];
  total: number;
  page: number;
  limit: number;
  total_pages: number;
}

export interface CourseDetail extends CourseListItem {
  instructor: InstructorInfo;
  category: CategorySummary;
  description: string;
  review_feedback: string | null;
  total_lectures: number;
  total_duration_sec: number;
  sections: Section[];
}

export interface CartItem {
  course_id: string;
  course_title: string;
  original_price: number;
  discount_amount: number;
  final_price: number;
  coupon_code: string | null;
  instructor_share_pct: number;
  thumbnail_url: string | null;
}

export interface CartResponse {
  items: CartItem[];
  subtotal: number;
  discount_total: number;
  total: number;
  coupon_code: string | null;
  currency: string;
}

export interface CouponValidateResponse {
  valid: boolean;
  code: string;
  discount_pct: number;
  is_instructor_referral: boolean;
  instructor_share_pct: number;
  course_id: string | null;
  cart: CartResponse;
}

export interface OrderItem {
  id: string;
  order_id: string;
  course_id: string;
  course_title: string;
  unit_price: number;
  coupon_code: string | null;
  instructor_share_pct: number;
}

export interface OrderResponse {
  id: string;
  user_id: string;
  total_amount: number;
  currency: string;
  payment_provider_id: string | null;
  status: "PEND" | "PAID" | "REFUND";
  created_at: string;
  items: OrderItem[];
}

export interface CheckoutResponse {
  order: OrderResponse;
  stripe_checkout_url: string | null;
  mock_checkout_url: string | null;
}

export interface PaymentCompletionResponse {
  order: OrderResponse;
  message: string;
}

export interface AdminDashboard {
  gmv: number;
  total_paid_orders: number;
  total_items_sold: number;
  instructor_payout_total: number;
  platform_net_revenue: number;
  currency: string;
  recent_orders: OrderResponse[];
}

export interface CertificateSummary {
  id: string;
  verification_code: string;
  student_name: string;
  course_title: string;
  pdf_url: string;
  issued_at: string;
}

export interface CertificateVerification extends CertificateSummary {
  valid: boolean;
  download_url: string;
}

export interface EnrollmentCourseItem {
  enrollment_id: string;
  course_id: string;
  course_title: string;
  course_slug: string;
  thumbnail_url: string | null;
  level: CourseLevel | null;
  progress_pct: number;
  enrolled_at: string;
  completed_at: string | null;
  certificate_code: string | null;
  certificate_pdf_url: string | null;
}

export interface QuizQuestionPublic {
  id: string;
  question: string;
  options: string[];
}

export interface QuizPublicResponse {
  id: string;
  lecture_id: string;
  passing_score: number;
  questions: QuizQuestionPublic[];
}

export interface QuizQuestionWithAnswer extends QuizQuestionPublic {
  correct_index: number;
}

export interface QuizEditorResponse {
  lecture_id: string;
  passing_score: number;
  questions: QuizQuestionWithAnswer[];
}

export interface LearnLectureItem {
  id: string;
  section_id: string;
  title: string;
  content_type: LectureContentType;
  article_content: string | null;
  media_id: string | null;
  stream_url: string | null;
  duration_sec: number;
  is_free_preview: boolean;
  sort_order: number;
  watched_seconds: number;
  is_completed: boolean;
  last_watched_at: string | null;
  quiz: QuizPublicResponse | null;
}

export interface LearnSectionItem {
  id: string;
  title: string;
  sort_order: number;
  lectures: LearnLectureItem[];
}

export interface CourseLearnResponse {
  enrollment_id: string;
  course_id: string;
  course_title: string;
  course_slug: string;
  progress_pct: number;
  enrolled_at: string;
  completed_at: string | null;
  certificate: CertificateSummary | null;
  sections: LearnSectionItem[];
}

export interface ProgressUpdateResponse {
  enrollment_id: string;
  lecture_id: string;
  watched_seconds: number;
  is_completed: boolean;
  progress_pct: number;
  completed_at: string | null;
  certificate: CertificateSummary | null;
}

export interface QuizSubmitResponse {
  lecture_id: string;
  score: number;
  passing_score: number;
  passed: boolean;
  correct_count: number;
  total_questions: number;
  lecture_completed: boolean;
  progress_pct: number;
  certificate: CertificateSummary | null;
}

export interface ReviewItem {
  id: string;
  user_id: string;
  user_name: string;
  course_id: string;
  rating: number;
  comment: string;
  created_at: string;
}

export interface PaginatedReviews {
  course_id: string;
  avg_rating: number;
  total_reviews: number;
  histogram: Record<string, number>;
  page: number;
  limit: number;
  items: ReviewItem[];
}

export interface QAThreadNode {
  id: string;
  lecture_id: string;
  user_id: string;
  user_name: string;
  parent_id: string | null;
  body: string;
  created_at: string;
  replies: QAThreadNode[];
}

export interface PendingCourseItem {
  id: string;
  instructor_id: string;
  instructor: InstructorInfo;
  category: CategorySummary;
  title: string;
  slug: string;
  subtitle: string;
  price: number;
  level: CourseLevel;
  status: CourseStatus;
  thumbnail_url: string | null;
  total_sections: number;
  total_lectures: number;
  created_at: string;
}

export interface PresignUploadResponse {
  media_id: string;
  upload_url: string;
  object_key: string;
  bucket: string;
  expires_in_seconds: number;
}
