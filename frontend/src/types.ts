export type Portal = "passenger" | "staff";
export type User = {
  id: string;
  username: string;
  display_name: string;
  role: Portal;
};
export type Station = {
  id: string;
  name: string;
  line_id: string;
  line_name: string;
  line_color: string;
  order: number;
  terminal: boolean;
};
export type HistoryEvent = {
  id: number;
  kind: string;
  message: string;
  created_at: string;
};
export type LostRequest = {
  id: string;
  number: string;
  description: string;
  lost_from: string;
  lost_to: string;
  station_id: string | null;
  station: Station | null;
  status: string;
  closed_reason: string | null;
  search_state: string;
  version: number;
  created_at: string;
  updated_at: string;
  history: HistoryEvent[];
  owner?: string;
  search_engine?: string;
  candidates?: Candidate[];
};
export type Item = {
  id: string;
  code: string;
  title: string;
  description: string;
  control_details: string;
  found_date: string | null;
  registered_at: string;
  station_id: string | null;
  station: Station | null;
  storage_location: string;
  status: string;
  version: number;
};
export type Candidate = {
  id: string;
  state: string;
  rank_score: number;
  lexical_score: number;
  cosine: number | null;
  reasons: string[];
  differences: string[];
  current: boolean;
  reserved_for_this_request: boolean;
  verification_note: string | null;
  item: Item;
};
export type Page<T> = {
  items: T[];
  total: number;
  offset: number;
  limit: number;
};
export type RequestPayload = {
  description: string;
  lost_from: string;
  lost_to: string;
  station_id: string | null;
};
