export type Role = "owner" | "client" | "garage" | "sorting";

export interface User {
  userId: string;
  email: string;
  role: Role;
  displayName: string;
  orgId?: string | null;
  orgName?: string | null;
  orgType?: string | null;
}

export interface Field {
  key: string;
  attr: string;
  label: string;
  unit?: string | null;
  kind: string;
  value: unknown;
  source: string;
  at?: string | null;
  author?: string | null;
  level: string;
  dynamic: boolean;
}

export interface Section {
  id: string;
  title: string;
  fields: Field[];
}

export interface ModuleHistory {
  value: number;
  source: string;
  at: string;
  author?: string | null;
  measuredOhms?: number | null;
}

export interface Inspection {
  inspectionId: string;
  severity: "None" | "Minor" | "Severe";
  description?: string;
  defects?: string[] | string;
  inspectedAt: string;
  author?: string;
}

export interface ModuleView {
  moduleId: string;
  index: number;
  initialResistance: number | null;
  limit: number | null;
  resistanceIncrease: number | null;
  currentResistance: number | null;
  ratio: number | null;
  faulty: boolean;
  lastSource?: string | null;
  lastAt?: string | null;
  history: ModuleHistory[];
  inspections?: Inspection[];
  latestInspection?: Inspection | null;
}

export interface Action {
  action: string;
  label: string;
  allowed: boolean;
  reason?: string | null;
}

export interface Measurement {
  measurementId: string;
  attribute: string;
  attributeId: string;
  value: number | string;
  unit?: string | null;
  moduleIndex?: number | null;
  source: string;
  measuredAt: string;
  author?: string | null;
  note?: string | null;
  measuredOhms?: number | null;
}

export interface EventItem {
  seq: number;
  type: string;
  at: string;
  actorName?: string;
  actorRole?: string;
  hash?: string;
  prevHash?: string;
  data?: Record<string, unknown>;
}

export interface StatusRequest {
  requestId: string;
  state: "AWAITING_CLIENT" | "OPEN" | "APPROVED" | "REJECTED" | "DECLINED_BY_CLIENT";
  clientConsent?: "YES" | "NO";
  consentAt?: string;
  consentComment?: string;
  diagnosis: string;
  faultyModules?: number[];
  warrantyUntil?: string;
  warrantyCovered?: boolean;
  createdAt: string;
  requestedByName?: string;
  garageName?: string;
  decisionReason?: string;
  decidedAt?: string;
  batteryPassportId: string;
}

export interface Transfer {
  transferId: string;
  state: "IN_TRANSFER" | "RECEIVED";
  createdAt: string;
  receivedAt?: string;
  fromOrgId?: string;
  fromOrgName?: string;
  toOrgId?: string;
  toOrgName?: string;
  fromName?: string;
  toName?: string;
  batteryPassportId: string;
}

export interface Decision {
  decisionId: string;
  option: string;
  recommended: string;
  accepted: boolean;
  score: number | null;
  demandId?: string;
  justification: string;
  decidedAt: string;
  authorName: string;
  centre?: string;
  batteryPassportId: string;
}

export interface PassportView {
  batteryPassportId: string;
  batteryId: string;
  model: { name: string; modelId: string };
  manufacturer: string;
  category: string;
  viewer: { role: Role | "public"; label: string; inScope: boolean; loggedIn: boolean; note?: string | null };
  sections: Section[];
  status: string | null;
  stage: { code: string; label: string } | null;
  location?: { orgId: string; name: string; type: string };
  modules: ModuleView[] | null;
  measurements: Measurement[] | null;
  workflow: {
    stage: string;
    removed: boolean;
    garageMeasurements: number;
    inspectedModules: number[];
    openRequest?: StatusRequest | null;
    lastRequest?: StatusRequest | null;
    transfer?: Transfer | null;
    decision?: Decision | null;
    clientConsent?: { clientLinked: boolean; requestId?: string; state?: string; clientConsent?: "YES" | "NO"; consentAt?: string; consentComment?: string };
  } | null;
  actions: Action[];
  events: EventItem[] | null;
  qr: { url?: string; issuedAt?: string } | null;
  editableStatic?: { key: string; attr: string; label: string; kind: string; value: unknown }[];
  warranty?: { until: string; covered: boolean };
  accidentReports?: { reportId: string; description: string; declaredAt: string; occurredAt?: string }[];
}

export interface BatteryRow {
  batteryPassportId: string;
  batteryId: string;
  model: string;
  category: string;
  chemistry: string;
  status: string;
  stage: string;
  stageLabel: string;
  location: string;
  locationType: string;
  soce: number | null;
  warrantyUntil?: string;
  qrIssuedAt?: string | null;
  openRequest?: string | null;
  decision?: string | null;
  transferState?: string | null;
  inspected?: number | null;
}

export interface Notification {
  notificationId: string;
  type: string;
  title: string;
  message: string;
  batteryPassportId?: string;
  link?: string;
  createdAt: string;
  read: boolean;
}

export interface Contribution {
  key: string;
  label: string;
  weight: number;
  score: number | null;
  input: string;
  effectiveWeight: number;
  contribution: number;
  dropped: boolean;
}

export interface DemandView {
  demandId: string;
  option: string;
  useCase: string;
  company: string;
  location: string;
  minSoce: number;
  deadline: string;
  capacityKwh: number;
  urgency: string;
  categoriesAccepted?: string[];
  chemistry?: string;
  open?: boolean;
}

export interface Recommendation {
  batteryPassportId: string;
  modules: { index: number; ratio: number | null; faulty: boolean; severity: string; description?: string }[];
  faultyModules: number[];
  checks: { name: string; passed: boolean; detail: string }[];
  options: Record<string, { eligible: boolean; why: string; demands: DemandView[] }>;
  score: number | null;
  contributions: Contribution[];
  recommendation: string;
  demand: DemandView | null;
  stoppedAt: string;
  reason: string | null;
  params: Record<string, number>;
  weights: Record<string, number>;
  profile: string;
}
