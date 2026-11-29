export type ModelEntry = { id: string; status: 'ready' | 'invalid'; reason?: string; manifest?: Record<string, any> };
export type Readiness = {
  service_ready: boolean; status: string; mode: string; environment: string;
  extractor: { ready: boolean; reason?: string; code?: string };
  schema: { ready: boolean; id: string | null; hash: string | null; dimension: number | null; reason?: string };
  models: ModelEntry[]; inference_ready: boolean; metadata_ready: boolean;
  analyses: { total: number; by_status: Record<string, number> }; experiment_count: number;
  frontend: { built: boolean; mode: string }; max_upload_bytes: number; next_step: string;
};
export type Prediction = { score: number; raw_margin: number; threshold: number; label: number; label_text: string; model_id: string; schema_id: string; schema_hash: string; feature_count: number; calibrated: boolean };
export type Group = { id: string; label: string; mean_absolute_sum: number; signed_sum: number; magnitude_percent: number | null };
export type Explanation = { status: string; error?: { code: string; message: string }; reason?: string; model_output?: string; unit?: string; base_value?: number; explained_output?: number; sum_shap?: number; additivity_checked?: boolean; group_shap?: { status: string; groups: Group[]; notice: string }; top_features?: { name: string; index: number; value: number; shap: number }[] };
export type Analysis = { id: string; display_name: string; source_kind: string; created_at: string; updated_at: string; status: string; model_id: string | null; sha256?: string; size?: number; metadata?: Record<string, any>; prediction: Prediction | null; explanation?: Explanation; timings?: Record<string, number | null | string>; error?: { code: string; message: string } | null; provenance: Record<string, any>; events?: { state: string; at: string }[]; notice?: string; schema_hash?: string };
export type Page = { items: Analysis[]; total: number; page: number; page_size: number };
export type RunSummary = { run_id: string; kind: string; created_at: string; dataset: string; model_id: string; status: string; source_run_id?: string };
export type Run = RunSummary & Record<string, any>;
