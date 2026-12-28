export type DateQualifier =
  | 'exact'
  | 'about'
  | 'calculated'
  | 'estimated'
  | 'before'
  | 'after'
  | 'between';

export interface CalendarDate {
  year: number;
  month: number | null;
  day: number | null;
}

export interface GenealogicalDate {
  qualifier: DateQualifier;
  value: CalendarDate;
  until: CalendarDate | null;
}

export type Sex = 'female' | 'male' | 'other' | 'unknown';

export interface LifeEvent {
  date: GenealogicalDate | null;
  place: string;
}

export interface PersonProfile {
  given_names: string;
  surname: string;
  sex: Sex;
  birth: LifeEvent;
  death: LifeEvent | null;
  biography: string;
}

export interface PersonSummary {
  id: number;
  given_names: string;
  surname: string;
  sex: Sex;
  birth_date: GenealogicalDate | null;
  death_date: GenealogicalDate | null;
  is_deceased: boolean;
  has_photo: boolean;
}

export type ParentLinkKind = 'birth' | 'adopted' | 'foster' | 'other';

export interface ParentRelation {
  link_id: number;
  kind: ParentLinkKind;
  person: PersonSummary;
}

export type PartnershipKind = 'marriage';

export type PartnershipEndReason = 'divorce' | 'annulment' | 'separation';

export interface PartnershipEnd {
  reason: PartnershipEndReason;
  date: GenealogicalDate | null;
}

export interface PartnershipTerms {
  kind: PartnershipKind;
  start: LifeEvent;
  end: PartnershipEnd | null;
}

export interface PartnerRelation {
  partnership_id: number;
  terms: PartnershipTerms;
  partner: PersonSummary;
}

export interface Person extends PersonProfile {
  id: number;
  has_photo: boolean;
  parents: ParentRelation[];
  children: ParentRelation[];
  partnerships: PartnerRelation[];
  updated_at: string;
}

export interface PersonChangeInput extends PersonProfile {
  updated_at: string;
}

export interface PeoplePage {
  count: number;
  next_offset: number | null;
  results: PersonSummary[];
}

export interface ParentLinkInput {
  parent_id: number;
  child_id: number;
  kind: ParentLinkKind;
}

export interface ParentLink {
  id: number;
  parent_id: number;
  child_id: number;
  kind: ParentLinkKind;
}

export interface PartnershipInput {
  first_partner_id: number;
  second_partner_id: number;
  terms: PartnershipTerms;
}

export interface Partnership {
  id: number;
  first_partner_id: number;
  second_partner_id: number;
  terms: PartnershipTerms;
}

export interface NewPersonLinkInput {
  person: PersonProfile;
  kind: ParentLinkKind;
}

export interface NewPersonPartnershipInput {
  person: PersonProfile;
  terms: PartnershipTerms;
}

export interface FamilyChart {
  focus_id: number;
  people: PersonSummary[];
  parent_links: ParentLink[];
  partnerships: Partnership[];
}

export interface TreeGraph {
  people: PersonSummary[];
  parent_links: ParentLink[];
  partnerships: Partnership[];
}

export interface Refusal {
  code: string;
  message: string;
}

export interface PageQueryInput {
  offset: number;
  limit: number;
}

export interface FamilyTreeSummary {
  id: number;
  name: string;
  is_sandbox: boolean;
  people_count: number;
  member_full_names: (string | null)[];
  member_count: number;
}

export interface FamilyTreeChoice {
  count: number;
  next_offset: number | null;
  results: FamilyTreeSummary[];
  last_opened_tree_id: number | null;
  start_refusal: Refusal | null;
}

export interface FamilyTreeOverview {
  id: number;
  name: string;
  is_sandbox: boolean;
  home_person_id: number | null;
  people_count: number;
  largest_upload_bytes: number;
}

export interface FamilyTreeNameInput {
  name: string;
}

export interface HomePersonInput {
  person_id: number | null;
}

export interface TreeMembershipForViewer {
  member_id: number;
  full_name: string | null;
  joined_at: string;
  inviter_id: number | null;
  can_be_removed: boolean;
}

export interface TreeMembershipOverview {
  count: number;
  next_offset: number | null;
  results: TreeMembershipForViewer[];
  viewer_member_id: number;
  can_leave: boolean;
  can_hand_over: boolean;
  can_delete: boolean;
  invitation_refusal: Refusal | null;
}

export interface HandOverInput {
  member_id: number;
}

export interface TreeInvitationForViewer {
  id: number;
  inviter_id: number;
  inviter_full_name: string | null;
  expires_at: string;
  can_be_cancelled: boolean;
}

export interface TreeInvitationPage {
  count: number;
  next_offset: number | null;
  results: TreeInvitationForViewer[];
}

export interface NewTreeInvitation {
  id: number;
  token: string;
  expires_at: string;
}

export interface TreeInvitationTokenInput {
  token: string;
}

export interface TreeInvitationPreview {
  tree_id: number;
  tree_name: string;
  inviter_full_name: string | null;
  people_count: number;
  expires_at: string;
  is_member: boolean;
  join_refusal: Refusal | null;
}

export interface AcceptedTreeInvitation {
  tree_id: number;
}

export interface Viewer {
  username: string;
  display_name: string;
  is_guest: boolean;
}

export interface SkippedRecord {
  location: string;
  reason: string;
}

export interface ImportReport {
  people_count: number;
  parent_link_count: number;
  partnership_count: number;
  photo_count: number;
  skipped: SkippedRecord[];
  skipped_count: number;
}

export interface ImportResult extends ImportReport {
  home_person_id: number | null;
}

export type ExportFormat = 'gedcom-5.5.1' | 'gedcom-7.0' | 'gedzip';

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    fields: Record<string, string[]>;
  };
}
