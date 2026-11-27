import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { Legend, StatCard, StatusBar, TaskRow } from "../components";
import type { AiDeadlineRisk, AiPlan, AiProvider, Task } from "../types";

export default function Dashboard() {
  const [tasks, setTasks] = useState<Task[] | null>(null);
  const [error, setError] = useState("");
  // "Plan my day" (AI)
  const [plan, setPlan] = useState<AiPlan | null>(null); const [planBusy, setPlanBusy] = useState(false); const [planErr, setPlanErr] = useState("");
  const [provider] = useState<AiProvider>("gemini");
  const [riskAnalysis, setRiskAnalysis] = useState<AiDeadlineRisk | null>(null);
  const [riskBusy, setRiskBusy] = useState(false);
  const [riskError, setRiskError] = useState("");
  const analyzeDeadlines = async () => {
    setRiskBusy(true); setRiskError("");
    try { setRiskAnalysis(await api.aiDeadlineRisk()); }
    catch (e) { setRiskError(e instanceof Error ? e.message : "AI request failed."); }
    finally { setRiskBusy(false); }
  };
  const makePlan = async () => {
    setPlanBusy(true); setPlanErr("");
    try { setPlan(await api.aiPlan(provider)); } catch (e) { setPlan(null); setPlanErr(e instanceof Error ? e.message : "AI request failed."); }
    finally { setPlanBusy(false); }
  };
  useEffect(() => { api.listTasks().then(setTasks).catch((e) => setError(e.message)); }, []);

  if (error) return <div className="error">{error}</div>;
  if (!tasks) return <p className="muted">Loading your tasks…</p>;

  const count = (s: Task["status"]) => tasks.filter((t) => t.status === s).length;
  const pending = count("pending"), progress = count("in_progress"), done = count("completed");
  const total = tasks.length;
  const pct = total ? Math.round((done / total) * 100) : 0;
  const recent = [...tasks].sort((a, b) => b.id - a.id).slice(0, 5); // newest first (ids grow with creation)

  return (
    <>
      <div className="stats">
        <StatCard label="Total Tasks" value={total} hint="Tasks in workspace" icon="☷" />
        <StatCard label="Pending" value={pending} hint="Waiting to be started" icon="◷" />
        <StatCard label="In Progress" value={progress} hint="Currently being worked on" icon="↗" />
        <StatCard label="Completed" value={done} hint="Successfully finished" icon="✓" />
      </div>

      {total > 0 && (
        <section className="panel panel-body" aria-label="Progress">
          <div className="progress-head"><span className="big">{pct}%</span><span className="muted">{done} of {total} tasks completed</span></div>
          <StatusBar pending={pending} in_progress={progress} completed={done} />
          <Legend pending={pending} in_progress={progress} completed={done} />
        </section>
      )}

      <section className="panel ai-intelligence">
        <div className="panel-header">
          <div><h2>AI Task Intelligence</h2><p>Spot deadline risks and get a recovery plan for your open tasks.</p></div>
          <div className="ai-row">
            <span className="ai-chip">Gemini</span>
            <button className="btn btn-primary" onClick={analyzeDeadlines} disabled={riskBusy}>
              {riskBusy ? "Analysing…" : "Analyse My Tasks"}
            </button>
          </div>
        </div>
        {riskError && <div className="error ai-error" role="alert">{riskError}</div>}
        {!riskAnalysis ? (
          <div className="panel-body"><p className="muted">Analyse your tasks to see deadline risks, personalized recommendations, and a suggested recovery order.</p></div>
        ) : riskAnalysis.risk_assessments.length === 0 ? (
          <div className="panel-body">
            <p className="ai-summary">{riskAnalysis.summary}</p>
            <p className="ai-next-action"><strong>Recommended next action:</strong> {riskAnalysis.next_action}</p>
          </div>
        ) : (
          <div className="panel-body ai-intelligence-content">
            <p className="ai-summary">{riskAnalysis.summary} <span className="ai-chip">Gemini</span></p>
            <div className="risk-summary" aria-label="Risk summary">
              {(["High Risk", "Medium Risk", "Low Risk"] as const).map((level) => (
                <div className={`risk-count ${level.toLowerCase().replace(" ", "-")}`} key={level}>
                  <strong>{riskAnalysis.risk_assessments.filter((item) => item.risk === level).length}</strong>
                  <span>{level}</span>
                </div>
              ))}
            </div>
            <section className="ai-subsection">
              <h3>Task deadline risks</h3>
              <ul className="risk-task-list">
                {riskAnalysis.risk_assessments.map((item) => (
                  <li key={item.task_id}>
                    <div className="risk-task-heading">
                      <strong>{item.title}</strong><span className={`risk-badge ${item.risk.toLowerCase().replace(" ", "-")}`}>{item.risk}</span>
                    </div>
                    <p className="muted">{item.explanation}</p>
                  </li>
                ))}
              </ul>
            </section>
            <section className="ai-subsection">
              <h3>Recovery plan</h3>
              <ol className="ai-recovery-plan">
                {riskAnalysis.recovery_plan.map((item) => (
                  <li key={item.task_id}>
                    <strong>{item.title}</strong><p className="muted">{item.reason}</p>
                    {item.steps.length > 0 && <ul>{item.steps.map((step, index) => <li key={`${item.task_id}-${index}`}>{step}</li>)}</ul>}
                  </li>
                ))}
              </ol>
            </section>
            <section className="ai-subsection">
              <h3>Smart recommendations</h3>
              <ul className="ai-recommendations">{riskAnalysis.recommendations.map((item, index) => <li key={index}>{item}</li>)}</ul>
            </section>
            <p className="ai-next-action"><strong>Recommended next action:</strong> {riskAnalysis.next_action}</p>
          </div>
        )}
      </section>

      <section className="panel">
        <div className="panel-header">
          <div><h2>✨ Plan my day</h2><p>AI suggests what to do first from your open tasks.</p></div>
          <div className="ai-row">
            <span className="ai-chip">Gemini</span>
            <button className="btn btn-primary" onClick={makePlan} disabled={planBusy || total - done === 0}>{planBusy ? "Thinking…" : "Plan my day"}</button>
          </div>
        </div>
        {planErr && <div className="error" role="alert">{planErr}</div>}
        {plan && (
          <div className="panel-body">
            <p className="ai-summary">{plan.summary} <span className="ai-chip">{plan.provider === "gemini" ? "Gemini" : "Grok"}</span></p>
            <ol className="ai-plan">{plan.plan.map((p) => <li key={p.task_id}><strong>{p.title}</strong><span className="muted"> — {p.reason}</span></li>)}</ol>
          </div>
        )}
      </section>

      <section className="panel">
        <div className="panel-header">
          <div><h2>Recent Tasks</h2><p>Your latest tasks at a glance.</p></div>
          <Link className="btn btn-secondary" to="/tasks">View All →</Link>
        </div>
        {recent.length === 0 ? (
          <div className="empty"><h3>No tasks yet</h3><Link to="/tasks?new=1">Add your first task</Link></div>
        ) : (
          <div className="task-list">{recent.map((t) => <TaskRow key={t.id} task={t} />)}</div>
        )}
      </section>
    </>
  );
}
