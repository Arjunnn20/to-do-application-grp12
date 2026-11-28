export type Status = "pending" | "in_progress" | "completed";
export type Priority = "low" | "medium" | "high";
export type Role = "user" | "admin";
export interface Task {
  id: number; title: string; description: string | null;
  category_id: number | null;
  status: Status; priority: Priority; due_date: string | null; created_at: string;
}
export type TaskInput = Pick<Task, "title" | "description" | "priority" | "due_date"> & {
  status?: Status;
  category_id?: number | null;
};
export interface Category { id: number; name: string; }

/** Admin view: one registered user with their task counts per status. */
export interface AdminUser {
  id: number; name: string; email: string; role: Role; created_at: string;
  pending: number; in_progress: number; completed: number; total: number;
}

export type AiProvider = "gemini" | "grok";
export interface AiParsedTask { title: string; description: string | null; priority: Priority; due_date: string | null; provider: AiProvider; }
export interface AiPlan { summary: string; plan: { task_id: number; title: string; reason: string }[]; provider: AiProvider; }
export type DeadlineRiskLevel = "Low Risk" | "Medium Risk" | "High Risk";
export interface AiDeadlineRisk {
  summary: string;
  risk_assessments: { task_id: number; title: string; risk: DeadlineRiskLevel; explanation: string }[];
  recovery_plan: { task_id: number; title: string; reason: string; steps: string[] }[];
  recommendations: string[];
  next_action: string;
  provider: "gemini";
}
