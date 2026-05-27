import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  AlertTriangle,
  ClipboardList,
  Database,
  FileJson,
  FileText,
  Link as LinkIcon,
  Pencil,
  Trash2,
  Download,
  Search,
  Sparkles,
  UploadCloud,
  Utensils,
} from 'lucide-react';
import './styles.css';

const API_BASE = 'http://localhost:8000';
const RESTRICTION_OPTIONS = [
  'Vegetarian',
  'Vegan',
  'Low sugar',
  'Low sodium',
  'Gluten-free',
  'Lactose-free',
  'Egg-free',
  'Indian meals',
  'Budget-friendly',
  'High protein',
];

function App() {
  const [documents, setDocuments] = useState([]);
  const [selected, setSelected] = useState(null);
  const [structuredJson, setStructuredJson] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [uploadState, setUploadState] = useState({ status: 'idle', message: '' });
  const [dietState, setDietState] = useState({ status: 'idle', message: '' });
  const [dietPlans, setDietPlans] = useState([]);
  const [selectedRestrictions, setSelectedRestrictions] = useState(['Indian meals']);
  const [dietForm, setDietForm] = useState({
    restrictions: '',
    goals: 'Create a practical diet chart that addresses abnormal labs and supports deficiencies safely.',
    model: '',
  });
  const [metadataForm, setMetadataForm] = useState({
    patient_name: '',
    patient_id: '',
    report_date: '',
    filename: '',
  });
  const [activeTab, setActiveTab] = useState('summary');

  useEffect(() => {
    refreshDocuments();
  }, []);

  async function refreshDocuments() {
    const response = await fetch(`${API_BASE}/documents`);
    if (response.ok) {
      const data = await response.json();
      setDocuments(data);
      if (!selected && data.length) {
        await loadDocument(data[0].id);
      }
    }
  }

  async function loadDocument(id) {
    const response = await fetch(`${API_BASE}/documents/${id}`);
    if (!response.ok) return;
    const data = await response.json();
    setSelected(data);
    setMetadataForm({
      patient_name: data.patient_name || '',
      patient_id: data.patient_id || '',
      report_date: data.report_date || '',
      filename: data.filename || '',
    });
    setStructuredJson(null);
    await loadDietPlans(id);
    setActiveTab('summary');
  }

  async function loadDietPlans(id) {
    const response = await fetch(`${API_BASE}/documents/${id}/diet-plans`);
    if (response.ok) {
      setDietPlans(await response.json());
    }
  }

  async function loadJson() {
    if (!selected) return;
    const response = await fetch(`${API_BASE}/documents/${selected.id}/json`);
    if (response.ok) {
      setStructuredJson(await response.json());
      setActiveTab('json');
    }
  }

  async function uploadFile(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.append('file', file);
    setUploadState({ status: 'loading', message: `Processing ${file.name}...` });
    const response = await fetch(`${API_BASE}/documents/upload`, {
      method: 'POST',
      body: form,
    });
    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: 'Upload failed.' }));
      setUploadState({ status: 'error', message: error.detail || 'Upload failed.' });
      return;
    }
    const data = await response.json();
    setUploadState({ status: 'success', message: 'Report processed successfully.' });
    await refreshDocuments();
    await loadDocument(data.id);
  }

  async function runSearch(event) {
    event.preventDefault();
    if (!searchQuery.trim()) {
      setSearchResults([]);
      return;
    }
    const response = await fetch(`${API_BASE}/search?q=${encodeURIComponent(searchQuery)}`);
    if (response.ok) {
      setSearchResults(await response.json());
    }
  }

  async function generateDemo() {
    setUploadState({ status: 'success', message: 'A sample report already exists in demo_reports/sample_lab_report.txt.' });
  }

  async function createDietPlan(event) {
    event.preventDefault();
    if (!selected) return;
    setDietState({ status: 'loading', message: 'Generating diet chart from lab findings...' });
    const response = await fetch(`${API_BASE}/documents/${selected.id}/diet-plans`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        restrictions: buildRestrictionText(selectedRestrictions, dietForm.restrictions),
        goals: dietForm.goals,
        model: dietForm.model || null,
      }),
    });
    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: 'Could not generate diet chart.' }));
      setDietState({ status: 'error', message: error.detail || 'Could not generate diet chart.' });
      return;
    }
    const plan = await response.json();
    setDietPlans([plan, ...dietPlans]);
    setDietState({ status: 'success', message: `Saved diet chart using ${plan.model_name}.` });
  }

  async function saveMetadata(event) {
    event.preventDefault();
    if (!selected) return;
    const response = await fetch(`${API_BASE}/documents/${selected.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(metadataForm),
    });
    if (!response.ok) return;
    const data = await response.json();
    setSelected(data);
    await refreshDocuments();
  }

  async function deleteReport(id) {
    const response = await fetch(`${API_BASE}/documents/${id}`, { method: 'DELETE' });
    if (!response.ok) return;
    const remaining = documents.filter((document) => document.id !== id);
    setDocuments(remaining);
    if (selected?.id === id) {
      setSelected(null);
      setDietPlans([]);
      if (remaining.length) {
        await loadDocument(remaining[0].id);
      }
    }
  }

  const abnormalCount = useMemo(() => {
    if (!selected) return 0;
    return selected.lab_results.filter((item) => ['low', 'high', 'critical'].includes(item.status)).length;
  }, [selected]);
  const abnormalLabs = useMemo(() => {
    if (!selected) return [];
    return selected.lab_results.filter((item) => ['low', 'high', 'critical'].includes(item.status));
  }, [selected]);
  const groupedDocuments = useMemo(() => groupDocumentsByPatient(documents), [documents]);

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">M</div>
          <div>
            <h1>MediLens</h1>
            <p>Clinical document intelligence</p>
          </div>
        </div>

        <label className="upload-zone">
          <UploadCloud size={24} />
          <span>Upload lab report</span>
          <small>PDF, image, or text</small>
          <input type="file" onChange={uploadFile} accept=".txt,.csv,.json,.pdf,.png,.jpg,.jpeg,.tif,.tiff" />
        </label>
        <button className="secondary-button" onClick={generateDemo}>
          <FileText size={16} />
          Use sample report
        </button>
        {uploadState.message && <p className={`status-message ${uploadState.status}`}>{uploadState.message}</p>}

        <form className="search-box" onSubmit={runSearch}>
          <Search size={16} />
          <input value={searchQuery} onChange={(event) => setSearchQuery(event.target.value)} placeholder="Search hemoglobin low" />
        </form>

        {searchResults.length > 0 && (
          <section className="search-results">
            <h2>Search Results</h2>
            {searchResults.map((result) => (
              <button key={result.document.id} onClick={() => loadDocument(result.document.id)}>
                <span>{result.document.filename}</span>
                <small>score {result.score}</small>
              </button>
            ))}
          </section>
        )}

        <section className="history">
          <h2>Patients</h2>
          {groupedDocuments.map((group) => (
            <div className="patient-group" key={group.key}>
              <strong>{group.label}</strong>
              {group.documents.map((document) => (
                <div className={selected?.id === document.id ? 'history-row active' : 'history-row'} key={document.id}>
                  <button onClick={() => loadDocument(document.id)}>
                    <FileText size={16} />
                    <span>{document.report_date || document.filename}</span>
                  </button>
                  <button className="icon-button danger" onClick={() => deleteReport(document.id)} title="Delete report">
                    <Trash2 size={15} />
                  </button>
                </div>
              ))}
            </div>
          ))}
        </section>
      </aside>

      <section className="workspace">
        <header className="topbar">
          <div>
            <p className="eyebrow">Research prototype</p>
            <h2>{selected ? selected.filename : 'Upload a clinical lab report'}</h2>
          </div>
          <div className="topbar-actions">
            <button onClick={loadJson} disabled={!selected}>
              <FileJson size={16} />
              JSON
            </button>
          </div>
        </header>

        {!selected ? (
          <section className="hero-grid">
            <label className="upload-card">
              <UploadCloud size={34} />
              <span>Upload lab report</span>
              <small>PDF, image, or text report</small>
              <input type="file" onChange={uploadFile} accept=".txt,.csv,.json,.pdf,.png,.jpg,.jpeg,.tif,.tiff" />
            </label>
            <div className="workflow-card">
              <ClipboardList size={32} />
              <h3>Report to diet chart</h3>
              <p>Extract lab values, choose restrictions, generate a meal plan, and save it for the patient.</p>
            </div>
            <div className="workflow-card">
              <Database size={32} />
              <h3>Saved history</h3>
              <p>Every processed report and diet chart stays attached to the patient report.</p>
            </div>
          </section>
        ) : (
          <>
            <section className="workflow-strip">
              <div className="step-card complete">
                <UploadCloud size={18} />
                <span>Lab report uploaded</span>
              </div>
              <div className="step-card complete">
                <FileText size={18} />
                <span>{selected.lab_results.length} values extracted</span>
              </div>
              <button className="step-card action" onClick={() => setActiveTab('diet')}>
                <Utensils size={18} />
                <span>Create diet chart</span>
              </button>
            </section>

            <section className="metrics">
              <Metric label="Extracted labs" value={selected.lab_results.length} />
              <Metric label="Abnormal flags" value={abnormalCount} tone={abnormalCount ? 'warning' : 'ok'} />
              <Metric label="Patient" value={selected.patient_name || 'Unknown'} />
              <Metric label="Report date" value={selected.report_date || 'Unknown'} />
            </section>

            <nav className="tabs">
              <button className={activeTab === 'summary' ? 'active' : ''} onClick={() => setActiveTab('summary')}>Summary</button>
              <button className={activeTab === 'labs' ? 'active' : ''} onClick={() => setActiveTab('labs')}>Lab Values</button>
              <button className={activeTab === 'diet' ? 'active' : ''} onClick={() => setActiveTab('diet')}>Diet Plan</button>
              <button className={activeTab === 'ocr' ? 'active' : ''} onClick={() => setActiveTab('ocr')}>OCR Text</button>
              <button className={activeTab === 'json' ? 'active' : ''} onClick={loadJson}>JSON</button>
            </nav>

            {activeTab === 'summary' && (
              <section className="summary-grid">
                <article className="panel">
                  <h3>Clinical Summary</h3>
                  <p>{selected.summary}</p>
                  <button className="primary-button inline-action" onClick={() => setActiveTab('diet')}>
                    <Utensils size={16} />
                    Create diet chart
                  </button>
                </article>
                <form className="panel metadata-card" onSubmit={saveMetadata}>
                  <div className="panel-title-row">
                    <h3>Patient & Report</h3>
                    <Pencil size={18} />
                  </div>
                  <label>
                    Patient name
                    <input value={metadataForm.patient_name} onChange={(event) => setMetadataForm({ ...metadataForm, patient_name: event.target.value })} placeholder="Patient name" />
                  </label>
                  <label>
                    Patient ID
                    <input value={metadataForm.patient_id} onChange={(event) => setMetadataForm({ ...metadataForm, patient_id: event.target.value })} placeholder="Patient ID" />
                  </label>
                  <label>
                    Report date
                    <input value={metadataForm.report_date} onChange={(event) => setMetadataForm({ ...metadataForm, report_date: event.target.value })} placeholder="YYYY-MM-DD" />
                  </label>
                  <label>
                    Report name
                    <input value={metadataForm.filename} onChange={(event) => setMetadataForm({ ...metadataForm, filename: event.target.value })} placeholder="Report name" />
                  </label>
                  <button className="secondary-button" type="submit">Save details</button>
                </form>
                <article className="panel">
                  <h3>Abnormal Priorities</h3>
                  {abnormalLabs.length === 0 ? (
                    <p>No abnormal values were detected from extracted ranges.</p>
                  ) : (
                    <div className="priority-list">
                      {abnormalLabs.slice(0, 6).map((lab) => (
                        <div className="priority-item" key={lab.id}>
                          <StatusBadge status={lab.status} />
                          <strong>{lab.test_name}</strong>
                          <span>{formatValue(lab)} vs {lab.reference_range || 'unknown range'}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </article>
              </section>
            )}

            {activeTab === 'labs' && (
              <section className="panel">
                <h3>Structured Lab Results</h3>
                <div className="table">
                  <div className="table-row header">
                    <span>Test</span><span>Value</span><span>Range</span><span>Status</span>
                  </div>
                  {selected.lab_results.map((result) => (
                    <div className="table-row" key={result.id}>
                      <span>{result.test_name}</span>
                      <span>{formatValue(result)}</span>
                      <span>{result.reference_range || 'Unknown'}</span>
                      <StatusBadge status={result.status} />
                    </div>
                  ))}
                </div>
              </section>
            )}

            {activeTab === 'diet' && (
              <section className="diet-layout">
                <form className="panel diet-form builder-card" onSubmit={createDietPlan}>
                  <div className="panel-title-row">
                    <div>
                      <h3>Create Diet Chart</h3>
                      <p>Choose restrictions, add goals, then generate a saved patient-specific chart.</p>
                    </div>
                    <Utensils size={22} />
                  </div>
                  <div className="restriction-grid">
                    {RESTRICTION_OPTIONS.map((option) => (
                      <button
                        className={selectedRestrictions.includes(option) ? 'chip selected' : 'chip'}
                        key={option}
                        type="button"
                        onClick={() => toggleRestriction(option, selectedRestrictions, setSelectedRestrictions)}
                      >
                        {option}
                      </button>
                    ))}
                  </div>
                  <label>
                    Additional restrictions
                    <textarea
                      value={dietForm.restrictions}
                      onChange={(event) => setDietForm({ ...dietForm, restrictions: event.target.value })}
                      placeholder="Allergies, disliked foods, religious preferences, cooking limits..."
                    />
                  </label>
                  <label>
                    Diet chart goal
                    <textarea
                      value={dietForm.goals}
                      onChange={(event) => setDietForm({ ...dietForm, goals: event.target.value })}
                      placeholder="Improve glucose control, support low hemoglobin, weight maintenance..."
                    />
                  </label>
                  <label>
                    Ollama model
                    <input
                      value={dietForm.model}
                      onChange={(event) => setDietForm({ ...dietForm, model: event.target.value })}
                      placeholder="llama3.1"
                    />
                  </label>
                  <button className="primary-button" type="submit" disabled={dietState.status === 'loading'}>
                    <Sparkles size={16} />
                    Generate Diet Chart
                  </button>
                  {dietState.message && <p className={`status-message ${dietState.status}`}>{dietState.message}</p>}
                </form>

                <section className="panel saved-plans">
                  <h3>Saved Diet Charts</h3>
                  {dietPlans.length === 0 ? (
                    <p>No diet chart has been saved for this report yet.</p>
                  ) : (
                    dietPlans.map((plan) => (
                      <article className="diet-plan" key={plan.id}>
                        <header>
                          <strong>{plan.model_name}</strong>
                          <div className="diet-plan-actions">
                            <small>{new Date(plan.created_at).toLocaleString()}</small>
                            <button className="icon-button" onClick={() => downloadPlan(plan)} title="Download meal plan">
                              <Download size={15} />
                            </button>
                          </div>
                        </header>
                        <PlanChart plan={plan} />
                      </article>
                    ))
                  )}
                </section>
              </section>
            )}

            {activeTab === 'ocr' && (
              <section className="panel">
                <h3>OCR Text</h3>
                <pre>{selected.ocr_text}</pre>
              </section>
            )}

            {activeTab === 'json' && (
              <section className="panel">
                <h3>Structured JSON</h3>
                <pre>{JSON.stringify(structuredJson || selected, null, 2)}</pre>
              </section>
            )}
          </>
        )}
      </section>
    </main>
  );
}

function Metric({ label, value, tone }) {
  return (
    <div className={`metric ${tone || ''}`}>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function StatusBadge({ status }) {
  const showIcon = ['low', 'high', 'critical'].includes(status);
  return (
    <span className={`badge ${status}`}>
      {showIcon && <AlertTriangle size={14} />}
      {status}
    </span>
  );
}

function formatValue(result) {
  const value = result.value === null || result.value === undefined ? 'Unknown' : result.value;
  return `${value} ${result.unit || ''}`.trim();
}

function buildRestrictionText(selectedOptions, customText) {
  return [...selectedOptions, customText].filter(Boolean).join(', ');
}

function toggleRestriction(option, selected, setSelected) {
  if (selected.includes(option)) {
    setSelected(selected.filter((item) => item !== option));
    return;
  }
  setSelected([...selected, option]);
}

function groupDocumentsByPatient(documents) {
  const groups = new Map();
  documents.forEach((document) => {
    const key = document.patient_id || document.patient_name || 'Unknown patient';
    if (!groups.has(key)) {
      groups.set(key, {
        key,
        label: document.patient_name || document.patient_id || 'Unknown patient',
        documents: [],
      });
    }
    groups.get(key).documents.push(document);
  });
  return Array.from(groups.values());
}

function downloadPlan(plan) {
  const parsed = parsePlanJson(plan);
  const filename = `meal-plan-${plan.document_id}-${plan.id}.html`;
  const body = parsed ? renderDownloadHtml(parsed) : `<pre>${escapeHtml(plan.plan_text)}</pre>`;
  const blob = new Blob([
    `<!doctype html><html><head><meta charset="utf-8"><title>Meal Plan</title><style>${downloadCss()}</style></head><body>${body}</body></html>`,
  ], { type: 'text/html' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function parsePlanJson(plan) {
  if (!plan.plan_json) return null;
  try {
    return JSON.parse(plan.plan_json);
  } catch {
    return null;
  }
}

function PlanChart({ plan }) {
  const parsed = parsePlanJson(plan);
  if (!parsed) return <PlanText text={plan.plan_text} />;
  return (
    <div className="meal-chart">
      <div className="meal-chart-header">
        <h3>{parsed.title}</h3>
        <p>{parsed.goal}</p>
      </div>
      <section className="mini-card-grid">
        <InfoCard title="Lab priorities" items={parsed.lab_priorities} />
        <InfoCard title="Include" items={parsed.foods_to_include} />
        <InfoCard title="Limit" items={parsed.foods_to_limit} />
      </section>
      <div className="meal-table">
        <div className="meal-row header">
          <span>Day</span><span>Breakfast</span><span>Lunch</span><span>Snack</span><span>Dinner</span>
        </div>
        {parsed.days?.map((day) => (
          <div className="meal-row" key={day.day}>
            <strong>{day.day}</strong>
            <span>{day.breakfast}</span>
            <span>{day.lunch}</span>
            <span>{day.snack}</span>
            <span>{day.dinner}</span>
          </div>
        ))}
      </div>
      <section className="recipe-grid">
        {parsed.recipes?.map((recipe) => (
          <a className="recipe-card" href={recipe.url} target="_blank" rel="noreferrer" key={recipe.url}>
            <LinkIcon size={16} />
            <strong>{recipe.title}</strong>
            <small>{recipe.why}</small>
          </a>
        ))}
      </section>
      <InfoCard title="Follow-up notes" items={parsed.follow_up_notes} />
      <p className="disclaimer">{parsed.disclaimer}</p>
    </div>
  );
}

function InfoCard({ title, items = [] }) {
  return (
    <div className="info-card">
      <h4>{title}</h4>
      {items.slice(0, 8).map((item) => <p key={item}>{item}</p>)}
    </div>
  );
}

function PlanText({ text }) {
  return (
    <div className="plan-text">
      {text.split('\n').filter(Boolean).map((line, index) => {
        const trimmed = line.trim();
        if (trimmed.startsWith('## ')) {
          return <h4 key={index}>{trimmed.replace(/^##\s+/, '')}</h4>;
        }
        if (trimmed.startsWith('### ')) {
          return <h5 key={index}>{trimmed.replace(/^###\s+/, '')}</h5>;
        }
        if (trimmed.startsWith('# ')) {
          return <h3 key={index}>{trimmed.replace(/^#\s+/, '')}</h3>;
        }
        const url = trimmed.match(/https?:\/\/\S+/)?.[0];
        if (url) {
          const label = trimmed.replace(url, '').replace(/^-\s*/, '').replace(/:$/, '');
          return (
            <a className="recipe-link" href={url} target="_blank" rel="noreferrer" key={index}>
              <LinkIcon size={15} />
              {label || url}
            </a>
          );
        }
        if (trimmed.startsWith('-')) {
          return <p className="plan-bullet" key={index}>{trimmed}</p>;
        }
        return <p key={index}>{trimmed}</p>;
      })}
    </div>
  );
}

function escapeHtml(value) {
  return value.replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]));
}

function renderDownloadHtml(plan) {
  return `
    <h1>${escapeHtml(plan.title || '7-day meal plan')}</h1>
    <p>${escapeHtml(plan.goal || '')}</p>
    <h2>7-day meal chart</h2>
    <table>
      <thead><tr><th>Day</th><th>Breakfast</th><th>Lunch</th><th>Snack</th><th>Dinner</th></tr></thead>
      <tbody>${(plan.days || []).map((day) => `<tr><td>${escapeHtml(day.day || '')}</td><td>${escapeHtml(day.breakfast || '')}</td><td>${escapeHtml(day.lunch || '')}</td><td>${escapeHtml(day.snack || '')}</td><td>${escapeHtml(day.dinner || '')}</td></tr>`).join('')}</tbody>
    </table>
    <h2>Lab priorities</h2><ul>${(plan.lab_priorities || []).map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>
    <h2>Recipes</h2><ul>${(plan.recipes || []).map((recipe) => `<li><a href="${escapeHtml(recipe.url)}">${escapeHtml(recipe.title)}</a></li>`).join('')}</ul>
    <p>${escapeHtml(plan.disclaimer || '')}</p>
  `;
}

function downloadCss() {
  return 'body{font-family:Arial,sans-serif;margin:32px;color:#182026}table{border-collapse:collapse;width:100%;margin:16px 0}th,td{border:1px solid #ccd6da;padding:10px;text-align:left;vertical-align:top}th{background:#e8f3f2}h1,h2{color:#126a6f}';
}

createRoot(document.getElementById('root')).render(<App />);
