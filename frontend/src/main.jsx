import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  ArrowRight,
  ClipboardList,
  Eye,
  FileJson,
  FileText,
  Link as LinkIcon,
  ShieldCheck,
  Trash2,
  Download,
  LineChart,
  LogOut,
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
  const [session, setSession] = useState(() => {
    const saved = safeStorageGet('medilens-session');
    return safeJsonParse(saved);
  });
  const [documents, setDocuments] = useState([]);
  const [patients, setPatients] = useState([]);
  const [selectedPatient, setSelectedPatient] = useState(null);
  const [selected, setSelected] = useState(null);
  const [structuredJson, setStructuredJson] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [patientQuery, setPatientQuery] = useState('');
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
  const [trendData, setTrendData] = useState(null);
  const [compareData, setCompareData] = useState(null);
  const [activeTab, setActiveTab] = useState('summary');
  const [page, setPage] = useState('patients');
  const [workspaceState, setWorkspaceState] = useState({ status: 'idle', message: '' });

  useEffect(() => {
    if (session) {
      refreshWorkspace();
      return;
    }
    setPatients([]);
    setDocuments([]);
    setSelectedPatient(null);
    setSelected(null);
    setDietPlans([]);
    setTrendData(null);
    setCompareData(null);
  }, [session]);

  const abnormalCount = useMemo(() => {
    if (!selected) return 0;
    return selected.lab_results.filter((item) => ['low', 'high', 'critical'].includes(item.status)).length;
  }, [selected]);
  const abnormalLabs = useMemo(() => {
    if (!selected) return [];
    return selected.lab_results.filter((item) => ['low', 'high', 'critical'].includes(item.status));
  }, [selected]);
  const patientAbnormalCount = useMemo(() => {
    if (selectedPatient?.abnormal_count !== undefined) return selectedPatient.abnormal_count;
    return documents.reduce((count, document) => {
      if (selected?.id !== document.id) return count;
      return count + abnormalCount;
    }, 0);
  }, [selectedPatient, documents, selected, abnormalCount]);
  const canManage = session?.role === 'administrator';

  if (!session) {
    return <LoginScreen onLogin={(nextSession) => startSession(nextSession, setSession)} />;
  }

  async function refreshWorkspace() {
    if (session.role === 'administrator') {
      setPage('patients');
      await refreshPatients();
      return;
    }
    setSelectedPatient({ patient_id: session.patient_id, patient_name: session.display_name });
    await loadPatient(session.patient_id);
  }

  async function refreshPatients() {
    setWorkspaceState({ status: 'loading', message: 'Loading patients...' });
    const response = await authFetch(session, `${API_BASE}/patients${patientQuery.trim() ? `?q=${encodeURIComponent(patientQuery.trim())}` : ''}`).catch(() => null);
    if (!response?.ok) {
      setWorkspaceState({ status: 'error', message: 'Could not load patients.' });
      return;
    }
    const data = await response.json();
    setPatients(data);
    if (!data.length) {
      setDocuments([]);
      setSelectedPatient(null);
      setSelected(null);
    }
    setWorkspaceState({ status: 'success', message: '' });
  }

  async function loadPatient(patientId, patient = null) {
    setWorkspaceState({ status: 'loading', message: 'Loading patient workspace...' });
    const response = await authFetch(session, `${API_BASE}/patients/${encodeURIComponent(patientId)}/documents`).catch(() => null);
    if (!response?.ok) {
      setWorkspaceState({ status: 'error', message: 'Could not load patient history.' });
      return;
    }
    const data = await response.json();
    setSelectedPatient(patient || {
      patient_id: patientId,
      patient_name: data[0]?.patient_name || patientId,
      report_count: data.length,
    });
    setPage('patient-detail');
    setDocuments(data);
    await loadTrends(patientId);
    if (data.length) {
      await loadDocument(data[0].id);
      return;
    }
    setSelected(null);
    setDietPlans([]);
    setWorkspaceState({ status: 'success', message: '' });
  }

  async function loadDocument(id) {
    setWorkspaceState({ status: 'loading', message: 'Opening report...' });
    const response = await authFetch(session, `${API_BASE}/documents/${id}`).catch(() => null);
    if (!response?.ok) {
      setWorkspaceState({ status: 'error', message: 'Could not open that report.' });
      return;
    }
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
    if (data.patient_id) await loadTrends(data.patient_id);
    setActiveTab('summary');
    setWorkspaceState({ status: 'success', message: '' });
  }

  async function loadTrends(patientId) {
    if (!patientId) {
      setTrendData(null);
      setCompareData(null);
      return;
    }
    const [trends, compare] = await Promise.all([
      authFetch(session, `${API_BASE}/patients/${encodeURIComponent(patientId)}/trends`),
      authFetch(session, `${API_BASE}/patients/${encodeURIComponent(patientId)}/compare`),
    ]);
    if (trends.ok) setTrendData(await trends.json());
    if (compare.ok) setCompareData(await compare.json());
  }

  async function loadDietPlans(id) {
    const response = await authFetch(session, `${API_BASE}/documents/${id}/diet-plans`);
    if (response.ok) {
      setDietPlans(await response.json());
    }
  }

  async function loadJson() {
    if (!selected) return;
    const response = await authFetch(session, `${API_BASE}/documents/${selected.id}/json`);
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
    const response = await authFetch(session, `${API_BASE}/documents/upload`, {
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
    if (data.patient_id) {
      await refreshPatients();
      await loadPatient(data.patient_id);
    } else {
      await loadDocument(data.id);
    }
    event.target.value = '';
  }

  async function runSearch(event) {
    event.preventDefault();
    if (!searchQuery.trim()) {
      setSearchResults([]);
      return;
    }
    const response = await authFetch(session, `${API_BASE}/search?q=${encodeURIComponent(searchQuery)}`);
    if (response.ok) {
      const results = await response.json();
      setSearchResults(results);
      if (results[0]?.document?.patient_id) {
        await loadPatient(results[0].document.patient_id);
        await loadDocument(results[0].document.id);
      }
    }
  }

  async function generateDemo() {
    setUploadState({ status: 'success', message: 'A sample report already exists in demo_reports/sample_lab_report.txt.' });
  }

  async function createDietPlan(event) {
    event.preventDefault();
    if (!selected) return;
    setDietState({ status: 'loading', message: 'Generating diet chart from lab findings...' });
    const response = await authFetch(session, `${API_BASE}/documents/${selected.id}/diet-plans`, {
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
    const response = await authFetch(session, `${API_BASE}/documents/${selected.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(metadataForm),
    });
    if (!response.ok) return;
    const data = await response.json();
    setSelected(data);
    if (data.patient_id) await loadPatient(data.patient_id);
  }

  async function deleteReport(id) {
    if (session.role !== 'administrator') return;
    const response = await authFetch(session, `${API_BASE}/documents/${id}`, { method: 'DELETE' });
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

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">M</div>
          <div>
            <h1>MediLens</h1>
            <p>{session.role === 'administrator' ? 'Care team workspace' : 'Patient view'}</p>
          </div>
        </div>

        {canManage && (
          <>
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
          </>
        )}
        {uploadState.message && <p className={`status-message ${uploadState.status}`}>{uploadState.message}</p>}

        <nav className="side-nav">
          {canManage && (
            <button className={page === 'patients' ? 'active' : ''} onClick={() => { setPage('patients'); refreshPatients(); }}>
              <Search size={16} />
              Search patients
            </button>
          )}
        </nav>

        {canManage && <form className="search-box" onSubmit={(event) => { event.preventDefault(); refreshPatients(); }}>
          <Search size={16} />
          <input value={patientQuery} onChange={(event) => setPatientQuery(event.target.value)} placeholder="Search patients" />
        </form>}

        <form className="search-box" onSubmit={runSearch}>
          <Search size={16} />
          <input value={searchQuery} onChange={(event) => setSearchQuery(event.target.value)} placeholder="Search reports" />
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
          <h2>{canManage ? 'Patients' : 'My Reports'}</h2>
          {canManage && patients.length === 0 && (
            <p className="muted-copy">{canManage ? 'Upload a report to start a patient timeline.' : 'No reports are linked to this patient ID yet.'}</p>
          )}
          {canManage ? patients.map((patient) => (
            <button className={selectedPatient?.patient_id === patient.patient_id ? 'patient-button active' : 'patient-button'} key={patient.patient_id} onClick={() => loadPatient(patient.patient_id, patient)}>
              <strong>{patient.patient_name || patient.patient_id}</strong>
              <span>{patient.report_count} reports · {patient.abnormal_count} flags</span>
            </button>
          )) : documents.map((document) => (
            <button className={selected?.id === document.id ? 'patient-button active' : 'patient-button'} key={document.id} onClick={() => loadDocument(document.id)}>
              <strong>{document.report_date || document.filename}</strong>
              <span>{document.filename}</span>
            </button>
          ))}
        </section>
        <button className="secondary-button" onClick={() => logout(setSession)}>
          <LogOut size={16} />
          Sign out
        </button>
      </aside>

      <section className="workspace">
        <header className="topbar">
          <div>
            <p className="eyebrow">{session.hospital_name} · {session.display_name}</p>
            <h2>{page === 'patients' ? 'Find a patient' : selectedPatient ? selectedPatient.patient_name || selectedPatient.patient_id : 'Patient workspace'}</h2>
          </div>
          <div className="topbar-actions">
            <button onClick={loadJson} disabled={!selected}>
              <FileJson size={16} />
              JSON
            </button>
          </div>
        </header>
        {workspaceState.message && <p className={`status-message ${workspaceState.status}`}>{workspaceState.message}</p>}

        {page === 'patients' && canManage ? (
          <section className="patient-search-page">
            <form className="patient-search-bar" onSubmit={(event) => { event.preventDefault(); refreshPatients(); }}>
              <Search size={20} />
              <input value={patientQuery} onChange={(event) => setPatientQuery(event.target.value)} placeholder="Search by patient name or ID" />
              <button className="primary-button" type="submit">Search</button>
            </form>

            <form className="patient-search-bar compact" onSubmit={runSearch}>
              <Search size={18} />
              <input value={searchQuery} onChange={(event) => setSearchQuery(event.target.value)} placeholder="Search report text, labs, or summaries" />
              <button className="secondary-button" type="submit">Search reports</button>
            </form>

            {searchResults.length > 0 && (
              <section className="panel">
                <h3>Report Matches</h3>
                <div className="result-list">
                  {searchResults.map((result) => (
                    <button key={result.document.id} onClick={() => { loadPatient(result.document.patient_id); loadDocument(result.document.id); }}>
                      <strong>{result.document.patient_name || result.document.patient_id || 'Unknown patient'}</strong>
                      <span>{result.document.filename} / score {result.score}</span>
                    </button>
                  ))}
                </div>
              </section>
            )}

            <section className="patient-card-grid">
              {patients.length === 0 ? (
                <article className="panel empty-panel">
                  <h3>No patients found</h3>
                  <p>Upload a report with patient metadata or adjust the search.</p>
                </article>
              ) : patients.map((patient) => (
                <button className="patient-card" key={patient.patient_id} onClick={() => loadPatient(patient.patient_id, patient)}>
                  <strong>{patient.patient_name || patient.patient_id}</strong>
                  <span>{patient.patient_id}</span>
                  <p>{patient.latest_summary}</p>
                  <small>{patient.report_count} reports / {patient.abnormal_count} flags / latest {patient.latest_report_date || 'unknown'}</small>
                </button>
              ))}
            </section>
          </section>
        ) : !selectedPatient ? (
          <section className="hero-grid">
            <label className={canManage ? 'upload-card' : 'upload-card disabled-card'}>
              <UploadCloud size={34} />
              <span>{canManage ? 'Upload lab report' : 'No reports assigned'}</span>
              <small>{canManage ? 'PDF, image, or text report' : 'Ask the hospital administrator to assign reports to your patient ID.'}</small>
              {canManage && <input type="file" onChange={uploadFile} accept=".txt,.csv,.json,.pdf,.png,.jpg,.jpeg,.tif,.tiff" />}
            </label>
            <div className="workflow-card">
              <ClipboardList size={32} />
              <h3>Turn noisy reports into clear priorities</h3>
              <p>Extract lab values, surface abnormal findings, and keep the source text ready for review.</p>
            </div>
            <div className="workflow-card">
              <LineChart size={32} />
              <h3>Make follow-up visits faster</h3>
              <p>Track change across dated reports, compare latest results, and generate patient-friendly nutrition plans.</p>
            </div>
          </section>
        ) : (
          <>
            <section className="metrics">
              <Metric label="Reports" value={documents.length} />
              <Metric label="Abnormal flags" value={patientAbnormalCount} tone={patientAbnormalCount ? 'warning' : 'ok'} />
              <Metric label="Patient ID" value={selectedPatient.patient_id} />
              <Metric label="Latest report" value={documents[0]?.report_date || documents[0]?.filename || 'None'} />
            </section>

            {selected && (
              <form className="panel patient-detail-panel" onSubmit={saveMetadata}>
                <div className="panel-title-row">
                  <h3>Patient Details</h3>
                  {canManage && <button className="secondary-button" type="submit">Save details</button>}
                </div>
                <div className="patient-detail-fields">
                  <label>
                    Patient name
                    <input value={metadataForm.patient_name} onChange={(event) => setMetadataForm({ ...metadataForm, patient_name: event.target.value })} disabled={!canManage} placeholder="Patient name" />
                  </label>
                  <label>
                    Patient ID
                    <input value={metadataForm.patient_id} onChange={(event) => setMetadataForm({ ...metadataForm, patient_id: event.target.value })} disabled={!canManage} placeholder="Patient ID" />
                  </label>
                  <label>
                    Latest report date
                    <input value={metadataForm.report_date} onChange={(event) => setMetadataForm({ ...metadataForm, report_date: event.target.value })} disabled={!canManage} placeholder="YYYY-MM-DD" />
                  </label>
                  <label>
                    Latest report
                    <input value={metadataForm.filename} onChange={(event) => setMetadataForm({ ...metadataForm, filename: event.target.value })} disabled={!canManage} placeholder="Report name" />
                  </label>
                </div>
              </form>
            )}

            <nav className="tabs">
              <button className={activeTab === 'summary' ? 'active' : ''} onClick={() => setActiveTab('summary')}>Summary & Analytics</button>
              <button className={activeTab === 'history' ? 'active' : ''} onClick={() => setActiveTab('history')}>History</button>
              <button className={activeTab === 'diet' ? 'active' : ''} onClick={() => setActiveTab('diet')}>Diet Chart</button>
              <button className={activeTab === 'labs' ? 'active' : ''} onClick={() => setActiveTab('labs')}>Lab Values</button>
              <button className={activeTab === 'ocr' ? 'active' : ''} onClick={() => setActiveTab('ocr')}>OCR Text</button>
              <button className={activeTab === 'json' ? 'active' : ''} onClick={loadJson}>JSON</button>
            </nav>

            {!selected && <section className="panel"><h3>No report selected</h3><p>Upload or select a report to review clinical details.</p></section>}

            {selected && activeTab === 'summary' && (
              <section className="overview-layout">
                <article className="panel dashboard-summary">
                  <h3>Latest Summary</h3>
                  <p>{selected.summary}</p>
                  {abnormalLabs.length > 0 && (
                    <div className="priority-list compact-list">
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
                <TrendView trendData={trendData} compareData={compareData} />
              </section>
            )}

            {activeTab === 'history' && (
              <section className="panel">
                <div className="panel-title-row">
                  <h3>History</h3>
                  <small>Select a report to inspect details</small>
                </div>
                <div className="report-list">
                  {documents.map((document) => (
                    <div className={selected?.id === document.id ? 'report-row active' : 'report-row'} key={document.id}>
                      <button onClick={() => loadDocument(document.id)}>
                        <FileText size={16} />
                        <span>{document.report_date || document.filename}</span>
                        <small>{document.filename}</small>
                      </button>
                      {canManage && (
                        <button className="icon-button danger" onClick={() => deleteReport(document.id)} title="Delete report">
                          <Trash2 size={15} />
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </section>
            )}

            {selected && activeTab === 'labs' && (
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

            {selected && activeTab === 'diet' && (
              <section className="panel saved-plans">
                <div className="panel-title-row">
                  <h3>Latest Diet Chart</h3>
                  {canManage && (
                    <button className="primary-button" onClick={() => setActiveTab('diet-builder')}>
                      <Sparkles size={16} />
                      Create diet plan
                    </button>
                  )}
                </div>
                {dietPlans.length === 0 ? (
                  <p>No diet chart has been saved for this report yet.</p>
                ) : (
                  <article className="diet-plan" key={dietPlans[0].id}>
                    <header>
                      <strong>{dietPlans[0].model_name}</strong>
                      <div className="diet-plan-actions">
                        <small>{new Date(dietPlans[0].created_at).toLocaleString()}</small>
                        <button className="icon-button" onClick={() => downloadPlan(dietPlans[0], session)} title="Download meal plan">
                          <Download size={15} />
                        </button>
                      </div>
                    </header>
                    <PlanChart plan={dietPlans[0]} />
                  </article>
                )}
              </section>
            )}

            {selected && activeTab === 'diet-builder' && (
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
                  <button className="secondary-button" type="button" onClick={() => setActiveTab('diet')}>Back to latest chart</button>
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
                            <button className="icon-button" onClick={() => downloadPlan(plan, session)} title="Download meal plan">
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

            {selected && activeTab === 'ocr' && (
              <section className="panel">
                <h3>OCR Text</h3>
                <pre>{selected.ocr_text}</pre>
              </section>
            )}

            {selected && activeTab === 'json' && (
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

function LoginScreen({ onLogin }) {
  const [form, setForm] = useState({ role: 'administrator', hospital_slug: 'demo-hospital', user_id: 'admin', password: 'Admin@12345' });
  const [error, setError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError('');
    setIsSubmitting(true);
    const response = await fetch(`${API_BASE}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(form),
    }).catch(() => null);
    setIsSubmitting(false);
    if (!response?.ok) {
      setError('Could not sign in. Make sure the API is running, then try again.');
      return;
    }
    const session = await response.json();
    onLogin(session);
  }

  return (
    <main className="login-page">
      <section className="login-story">
        <div className="brand login-brand">
          <div className="brand-mark">ML</div>
          <div>
            <h1>MediLens</h1>
            <p>Lab intelligence for care teams and patients</p>
          </div>
        </div>
        <h2>From raw lab reports to a clear next visit.</h2>
        <p>Upload a report, review abnormal findings, track patient trends, and turn the result into a practical diet chart that can be saved or exported.</p>
        <div className="value-list">
          <ValueItem icon={ShieldCheck} title="Clinician-controlled" text="Admins manage reports, metadata, deletion, and patient assignment." />
          <ValueItem icon={Eye} title="Patient-ready" text="Patients only see reports linked to their own patient ID." />
          <ValueItem icon={LineChart} title="Longitudinal" text="Repeated reports become trend cards and latest-vs-previous comparisons." />
        </div>
      </section>

      <form className="login-card" onSubmit={submit}>
        <div>
          <p className="eyebrow">Secure workspace</p>
          <h2>Sign in</h2>
        </div>
        <div className="role-switch">
          <button type="button" className={form.role === 'administrator' ? 'selected' : ''} onClick={() => setForm({ ...form, role: 'administrator', user_id: 'admin', password: 'Admin@12345' })}>Administrator</button>
          <button type="button" className={form.role === 'patient' ? 'selected' : ''} onClick={() => setForm({ ...form, role: 'patient', user_id: 'P-42', password: 'Patient@12345' })}>Patient</button>
        </div>
        <label>
          Hospital
          <input value={form.hospital_slug} onChange={(event) => setForm({ ...form, hospital_slug: event.target.value })} />
        </label>
        <label>
          {form.role === 'patient' ? 'Patient ID' : 'Administrator ID'}
          <input value={form.user_id} onChange={(event) => setForm({ ...form, user_id: event.target.value })} />
        </label>
        <label>
          Password
          <input value={form.password} onChange={(event) => setForm({ ...form, password: event.target.value })} type="password" placeholder="Password" autoComplete="current-password" />
        </label>
        <button className="primary-button" type="submit" disabled={isSubmitting}>
          {isSubmitting ? 'Signing in...' : 'Continue'}
          <ArrowRight size={16} />
        </button>
        {error && <p className="status-message error">{error}</p>}
        <p className="login-note">Seeded local credentials: demo-hospital / admin / Admin@12345 or P-42 / Patient@12345.</p>
      </form>
    </main>
  );
}

function ValueItem({ icon: Icon, title, text }) {
  return (
    <div className="value-item">
      <Icon size={18} />
      <div>
        <strong>{title}</strong>
        <span>{text}</span>
      </div>
    </div>
  );
}

function StatusBadge({ status }) {
  return (
    <span className={`badge ${status}`}>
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

async function downloadPlan(plan, session) {
  const response = await authFetch(session, `${API_BASE}/diet-plans/${plan.id}/pdf`);
  if (!response.ok) return;
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `meal-plan-${plan.document_id}-${plan.id}.pdf`;
  link.click();
  URL.revokeObjectURL(url);
}

function logout(setSession) {
  safeStorageRemove('medilens-session');
  setSession(null);
}

function startSession(session, setSession) {
  safeStorageSet('medilens-session', JSON.stringify(session));
  setSession(session);
}

function authFetch(session, url, options = {}) {
  return fetch(url, {
    ...options,
    headers: {
      ...(options.headers || {}),
      Authorization: `Bearer ${session.access_token}`,
    },
  });
}

function safeJsonParse(value) {
  if (!value) return null;
  try {
    const parsed = JSON.parse(value);
    if (!parsed?.access_token || !parsed?.hospital_id || !parsed?.role) {
      safeStorageRemove('medilens-session');
      return null;
    }
    return parsed;
  } catch {
    safeStorageRemove('medilens-session');
    return null;
  }
}

function safeStorageGet(key) {
  try {
    return globalThis.localStorage?.getItem(key) || null;
  } catch {
    return null;
  }
}

function safeStorageSet(key, value) {
  try {
    globalThis.localStorage?.setItem(key, value);
  } catch {
    // Storage can be unavailable in embedded browser contexts.
  }
}

function safeStorageRemove(key) {
  try {
    globalThis.localStorage?.removeItem(key);
  } catch {
    // Storage can be unavailable in embedded browser contexts.
  }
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

function TrendView({ trendData, compareData }) {
  const seriesEntries = Object.entries(trendData?.series || {});
  return (
    <section className="trend-layout">
      <article className="panel">
        <div className="panel-title-row">
          <h3>Trend Analysis</h3>
          <LineChart size={20} />
        </div>
        <p>{trendData?.report_count || 0} reports available for this patient.</p>
        <div className="trend-grid">
          {seriesEntries.length === 0 ? (
            <p>Upload multiple dated reports with the same Patient ID to unlock trends.</p>
          ) : (
            seriesEntries.map(([name, points]) => <TrendCard key={name} name={name} points={points} />)
          )}
        </div>
      </article>
      <article className="panel">
        <h3>What changed?</h3>
        <p>{compareData?.summary}</p>
        <div className="change-list">
          {(compareData?.changes || []).map((change) => (
            <div className="change-item" key={change.test_name}>
              <strong>{change.test_name}</strong>
              <span>{change.previous} to {change.latest} {change.unit || ''}</span>
              <StatusBadge status={change.percent_change > 0 ? 'high' : 'low'} />
              <small>{change.percent_change}% change</small>
            </div>
          ))}
        </div>
      </article>
      <article className="panel">
        <h3>Insights</h3>
        <div className="priority-list">
          {(trendData?.insights || []).map((insight) => (
            <div className="priority-item" key={insight}>
              <LineChart size={15} />
              <span>{insight}</span>
            </div>
          ))}
        </div>
      </article>
    </section>
  );
}

function TrendCard({ name, points }) {
  const numericPoints = points.filter((point) => point.value !== null && point.value !== undefined);
  const chartSource = sampleTrendPoints(numericPoints, 12);
  const values = chartSource.map((point) => point.value);
  if (!values.length) return null;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const chartPoints = chartSource.map((point, index) => {
    const x = chartSource.length === 1 ? 50 : 10 + (index / (chartSource.length - 1)) * 80;
    const y = 82 - ((point.value - min) / range) * 58;
    return { ...point, x, y };
  });
  const svgPoints = chartPoints.map((point) => `${point.x},${point.y}`).join(' ');
  const latest = numericPoints[numericPoints.length - 1];
  const previous = numericPoints.length > 1 ? numericPoints[numericPoints.length - 2] : null;
  const delta = previous ? latest.value - previous.value : null;
  const deltaLabel = delta === null ? 'No prior value' : `${delta > 0 ? '+' : ''}${roundNumber(delta)} ${latest.unit || ''}`;
  return (
    <div className="trend-card">
      <div className="trend-card-header">
        <h4>{name}</h4>
        <span>{roundNumber(latest.value)} {latest.unit || ''}</span>
      </div>
      <div className="trend-meta">
        <span>{deltaLabel}</span>
        <StatusBadge status={latest.status || 'unknown'} />
      </div>
      <svg viewBox="0 0 100 100" preserveAspectRatio="none">
        <line className="trend-gridline" x1="10" x2="90" y1="24" y2="24" />
        <line className="trend-gridline" x1="10" x2="90" y1="53" y2="53" />
        <line className="trend-gridline" x1="10" x2="90" y1="82" y2="82" />
        <polyline className="trend-line" points={svgPoints} />
        {chartPoints.map((point) => (
          <circle className={`trend-dot ${point.status || ''}`} cx={point.x} cy={point.y} r={point === chartPoints[chartPoints.length - 1] ? '3.4' : '2.2'} key={`${point.document_id}-${point.date}-${point.value}`}>
            <title>{`${point.date}: ${point.value ?? 'Unknown'} ${point.unit || ''} (${point.status || 'unknown'})`}</title>
          </circle>
        ))}
      </svg>
      <div className="trend-range">
        <span>Min {roundNumber(min)}</span>
        <span>Max {roundNumber(max)}</span>
      </div>
    </div>
  );
}

function sampleTrendPoints(points, limit) {
  if (points.length <= limit) return points;
  const sampled = [];
  for (let index = 0; index < limit; index += 1) {
    const sourceIndex = Math.round((index / (limit - 1)) * (points.length - 1));
    sampled.push(points[sourceIndex]);
  }
  return sampled;
}

function roundNumber(value) {
  return Number.isInteger(value) ? value : Number(value).toFixed(1);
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

createRoot(document.getElementById('root')).render(<App />);
