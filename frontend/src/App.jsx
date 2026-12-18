import { useEffect, useState } from "react";
import "./App.css";

const API_BASE = "http://127.0.0.1:8000";

function formatError(errData) {
  if (!errData) return "Request failed";
  if (typeof errData.detail === "string") return errData.detail;
  if (Array.isArray(errData.detail)) {
    return errData.detail.map((e) => e.msg).join(", ");
  }
  return JSON.stringify(errData);
}

export default function App() {
  const [user, setUser] = useState(null); // { role: 'staff' | 'customer', name, email, customerId }
  const [loginRole, setLoginRole] = useState("staff");
  const [emailInput, setEmailInput] = useState("staff@bank.com");
  const [passwordInput, setPasswordInput] = useState("bank123");
  const [phoneInput, setPhoneInput] = useState("9876543210");
  const [loginError, setLoginError] = useState("");

  const [activeTab, setActiveTab] = useState("dashboard");
  const [banner, setBanner] = useState(null); // { type: 'success' | 'error', text }

  // Data states
  const [summary, setSummary] = useState(null);
  const [branchTotals, setBranchTotals] = useState([]);
  const [customers, setCustomers] = useState([]);
  const [accountsList, setAccountsList] = useState([]);
  const [selectedAccNo, setSelectedAccNo] = useState("1001");
  const [statement, setStatement] = useState(null);
  const [auditLogs, setAuditLogs] = useState([]);

  // Forms
  const [newCust, setNewCust] = useState({ name: "", email: "", phone: "", city: "Pune", dob: "1996-05-10" });
  const [newAcc, setNewAcc] = useState({ customer_id: 1, branch_id: 1, account_type: "SAVINGS", opening_deposit: 5000 });
  const [moneyForm, setMoneyForm] = useState({ account_no: 1001, type: "credit", amount: 2000, description: "Cash deposit" });
  const [transferForm, setTransferForm] = useState({ from_account: 1001, to_account: 1003, amount: 1500 });

  const showMessage = (type, text) => {
    setBanner({ type, text });
    setTimeout(() => setBanner(null), 5000);
  };

  const apiCall = async (path, options = {}) => {
    const res = await fetch(`${API_BASE}${path}`, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(formatError(data));
    }
    return data;
  };

  const loadAllData = async () => {
    try {
      const [sumData, branchData, custData, viewData] = await Promise.all([
        apiCall("/reports/bank-summary"),
        apiCall("/reports/branch-totals"),
        apiCall("/customers?page=1&page_size=100"),
        apiCall("/reports/summary-view"),
      ]);
      setSummary(sumData);
      setBranchTotals(branchData);
      setCustomers(custData);
      setAccountsList(viewData);
    } catch (err) {
      showMessage("error", `Could not connect to FastAPI: ${err.message}`);
    }
  };

  const loadStatementAndAudit = async (accNo) => {
    if (!accNo) return;
    try {
      const [stmtData, auditData] = await Promise.all([
        apiCall(`/accounts/${accNo}/statement`),
        apiCall(`/reports/audit/${accNo}`),
      ]);
      setStatement(stmtData);
      setAuditLogs(auditData);
    } catch (err) {
      showMessage("error", err.message);
    }
  };

  useEffect(() => {
    if (user) {
      loadAllData();
      loadStatementAndAudit(selectedAccNo);
    }
  }, [user]);

  const handleLogin = async (e) => {
    e.preventDefault();
    setLoginError("");
    if (loginRole === "staff") {
      if (emailInput === "staff@bank.com" && passwordInput === "bank123") {
        setUser({ role: "staff", name: "Branch Manager", email: "staff@bank.com" });
        setActiveTab("dashboard");
      } else {
        setLoginError("Invalid staff credentials. Use staff@bank.com / bank123");
      }
    } else {
      try {
        const allCustomers = await apiCall("/customers?page=1&page_size=100");
        const matched = allCustomers.find((c) => c.phone === phoneInput.trim());
        if (!matched) {
          setLoginError("No customer found with that 10-digit phone number.");
          return;
        }
        const viewData = await apiCall("/reports/summary-view");
        const custAccs = viewData.filter((a) => a.customer_name === matched.name);
        const defaultAcc = custAccs.length > 0 ? String(custAccs[0].account_no) : "1001";
        setSelectedAccNo(defaultAcc);
        setTransferForm((prev) => ({ ...prev, from_account: Number(defaultAcc) }));
        setUser({ role: "customer", name: matched.name, email: matched.email || matched.phone, customerId: matched.customer_id });
        setActiveTab("accounts");
      } catch (err) {
        setLoginError(`Backend error: ${err.message}. Is Uvicorn running on port 8000?`);
      }
    }
  };

  // Actions
  const handleCreateCustomer = async (e) => {
    e.preventDefault();
    try {
      const created = await apiCall("/customers", {
        method: "POST",
        body: JSON.stringify(newCust),
      });
      showMessage("success", `Customer "${created.name}" registered with ID #${created.customer_id}`);
      setNewCust({ name: "", email: "", phone: "", city: "Pune", dob: "1996-05-10" });
      loadAllData();
    } catch (err) {
      showMessage("error", err.message);
    }
  };

  const handleDeleteCustomer = async (id) => {
    try {
      const res = await apiCall(`/customers/${id}`, { method: "DELETE" });
      showMessage("success", res.message);
      loadAllData();
    } catch (err) {
      showMessage("error", err.message);
    }
  };

  const handleOpenAccount = async (e) => {
    e.preventDefault();
    try {
      const created = await apiCall("/accounts", {
        method: "POST",
        body: JSON.stringify({
          customer_id: Number(newAcc.customer_id),
          branch_id: Number(newAcc.branch_id),
          account_type: newAcc.account_type,
          opening_deposit: Number(newAcc.opening_deposit),
        }),
      });
      showMessage("success", `Opened Account #${created.account_no} (${created.category})`);
      loadAllData();
    } catch (err) {
      showMessage("error", err.message);
    }
  };

  const handleMoneyOperation = async (e) => {
    e.preventDefault();
    try {
      const res = await apiCall(`/accounts/${moneyForm.account_no}/${moneyForm.type}`, {
        method: "POST",
        body: JSON.stringify({
          amount: Number(moneyForm.amount),
          description: moneyForm.description || "Counter transaction",
        }),
      });
      showMessage("success", `${res.message}! New Balance: ₹${res.new_balance.toLocaleString()}`);
      loadAllData();
      loadStatementAndAudit(moneyForm.account_no);
    } catch (err) {
      showMessage("error", err.message);
    }
  };

  const handleStatusChange = async (accNo, newStatus) => {
    try {
      const res = await apiCall(`/accounts/${accNo}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: newStatus }),
      });
      showMessage("success", `Account #${accNo} status updated to ${res.status}`);
      loadAllData();
    } catch (err) {
      showMessage("error", err.message);
    }
  };

  const handleTransfer = async (e) => {
    e.preventDefault();
    try {
      const res = await apiCall("/transfers", {
        method: "POST",
        body: JSON.stringify({
          from_account: Number(transferForm.from_account),
          to_account: Number(transferForm.to_account),
          amount: Number(transferForm.amount),
        }),
      });
      showMessage(
        "success",
        `${res.message}! #${res.from_account.account_no}: ₹${res.from_account.balance} | #${res.to_account.account_no}: ₹${res.to_account.balance}`
      );
      loadAllData();
      loadStatementAndAudit(transferForm.from_account);
    } catch (err) {
      showMessage("error", err.message);
    }
  };

  // ---------------- LOGIN SCREEN ----------------
  if (!user) {
    return (
      <div className="login-wrapper">
        <div className="login-card">
          <h1>🏦 NovaBank Portal</h1>
          <p className="subtitle">FastAPI + Raw SQLite Banking Management System</p>

          <div className="role-tabs">
            <button
              type="button"
              className={`role-tab ${loginRole === "staff" ? "active" : ""}`}
              onClick={() => setLoginRole("staff")}
            >
              Bank Staff Login
            </button>
            <button
              type="button"
              className={`role-tab ${loginRole === "customer" ? "active" : ""}`}
              onClick={() => setLoginRole("customer")}
            >
              Customer Login
            </button>
          </div>

          {loginError && <div className="alert alert-error">{loginError}</div>}

          <form onSubmit={handleLogin}>
            {loginRole === "staff" ? (
              <>
                <div className="quick-fill">
                  <span>Demo: staff@bank.com / bank123</span>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => {
                      setEmailInput("staff@bank.com");
                      setPasswordInput("bank123");
                    }}
                  >
                    Auto-Fill
                  </button>
                </div>
                <div className="form-group">
                  <label>Staff Email</label>
                  <input type="email" value={emailInput} onChange={(e) => setEmailInput(e.target.value)} required />
                </div>
                <div className="form-group">
                  <label>Password</label>
                  <input type="password" value={passwordInput} onChange={(e) => setPasswordInput(e.target.value)} required />
                </div>
              </>
            ) : (
              <>
                <div className="quick-fill">
                  <span>Demo Riya Sharma: 9876543210</span>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => setPhoneInput("9876543210")}
                  >
                    Use Phone
                  </button>
                </div>
                <div className="form-group">
                  <label>Registered 10-Digit Phone Number</label>
                  <input
                    type="text"
                    maxLength={10}
                    value={phoneInput}
                    onChange={(e) => setPhoneInput(e.target.value)}
                    placeholder="e.g. 9876543210"
                    required
                  />
                </div>
              </>
            )}

            <button type="submit" className="btn btn-primary" style={{ width: "100%", marginTop: "8px" }}>
              Sign In to Portal
            </button>
          </form>
        </div>
      </div>
    );
  }

  // Filter accounts if logged in as a specific customer
  const visibleAccounts =
    user.role === "staff"
      ? accountsList
      : accountsList.filter((a) => a.customer_name === user.name);

  // ---------------- MAIN DASHBOARD ----------------
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div>
          <div className="brand">🏦 NovaBank UI</div>
          {user.role === "staff" && (
            <>
              <button
                className={`nav-btn ${activeTab === "dashboard" ? "active" : ""}`}
                onClick={() => setActiveTab("dashboard")}
              >
                📊 Bank Overview
              </button>
              <button
                className={`nav-btn ${activeTab === "customers" ? "active" : ""}`}
                onClick={() => setActiveTab("customers")}
              >
                👥 Customers
              </button>
            </>
          )}
          <button
            className={`nav-btn ${activeTab === "accounts" ? "active" : ""}`}
            onClick={() => setActiveTab("accounts")}
          >
            💳 Accounts & Deposit
          </button>
          <button
            className={`nav-btn ${activeTab === "transfers" ? "active" : ""}`}
            onClick={() => setActiveTab("transfers")}
          >
            💸 Money Transfer
          </button>
          <button
            className={`nav-btn ${activeTab === "statements" ? "active" : ""}`}
            onClick={() => {
              setActiveTab("statements");
              loadStatementAndAudit(selectedAccNo);
            }}
          >
            📜 Statement & Audit Log
          </button>
        </div>

        <div className="user-box">
          <div style={{ color: "#fff", fontWeight: 600 }}>{user.name}</div>
          <div style={{ marginBottom: "12px" }}>{user.role.toUpperCase()}</div>
          <button className="btn btn-danger btn-sm" style={{ width: "100%" }} onClick={() => setUser(null)}>
            Logout
          </button>
        </div>
      </aside>

      <main className="main-content">
        <div className="header-bar">
          <h2>
            {activeTab === "dashboard" && "Bank Overview & Branch Summary"}
            {activeTab === "customers" && "Customer Directory & Registration"}
            {activeTab === "accounts" && "Accounts, Deposits & Withdrawals"}
            {activeTab === "transfers" && "Atomic Money Transfers"}
            {activeTab === "statements" && "Account Statement & Trigger Audit Log"}
          </h2>
          <button className="btn btn-primary btn-sm" onClick={loadAllData}>
            ↻ Refresh Data
          </button>
        </div>

        {banner && (
          <div className={`alert ${banner.type === "success" ? "alert-success" : "alert-error"}`}>
            {banner.text}
          </div>
        )}

        {/* TAB 1: DASHBOARD */}
        {activeTab === "dashboard" && summary && (
          <>
            <div className="stats-grid">
              <div className="stat-card">
                <span>Total Accounts</span>
                <h3>{summary.total_accounts}</h3>
              </div>
              <div className="stat-card">
                <span>Total Bank Deposits</span>
                <h3>₹{summary.total_balance.toLocaleString()}</h3>
              </div>
              <div className="stat-card">
                <span>Average Balance</span>
                <h3>₹{summary.average_balance.toLocaleString()}</h3>
              </div>
              <div className="stat-card">
                <span>Highest Account</span>
                <h3>₹{summary.highest_balance.toLocaleString()}</h3>
              </div>
            </div>

            <div className="card">
              <h3>Branch Totals (SQL GROUP BY + LEFT JOIN)</h3>
              <table>
                <thead>
                  <tr>
                    <th>Branch ID</th>
                    <th>Branch Name</th>
                    <th>City</th>
                    <th>Accounts</th>
                    <th>Total Balance</th>
                  </tr>
                </thead>
                <tbody>
                  {branchTotals.map((b) => (
                    <tr key={b.branch_id}>
                      <td>#{b.branch_id}</td>
                      <td><strong>{b.branch_name}</strong></td>
                      <td>{b.city}</td>
                      <td>{b.account_count}</td>
                      <td>₹{b.total_balance.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        {/* TAB 2: CUSTOMERS */}
        {activeTab === "customers" && (
          <>
            <div className="card">
              <h3>Register New Customer (Pydantic + SQL INSERT)</h3>
              <form onSubmit={handleCreateCustomer} className="two-col">
                <div className="form-group">
                  <label>Full Name (auto Title-Case)</label>
                  <input
                    value={newCust.name}
                    onChange={(e) => setNewCust({ ...newCust, name: e.target.value })}
                    placeholder="e.g. rohan deshmukh"
                    required
                  />
                </div>
                <div className="form-group">
                  <label>Email</label>
                  <input
                    type="email"
                    value={newCust.email}
                    onChange={(e) => setNewCust({ ...newCust, email: e.target.value })}
                    placeholder="rohan@example.com"
                  />
                </div>
                <div className="form-group">
                  <label>Phone (10 digits, Unique)</label>
                  <input
                    maxLength={10}
                    value={newCust.phone}
                    onChange={(e) => setNewCust({ ...newCust, phone: e.target.value })}
                    placeholder="9811223344"
                    required
                  />
                </div>
                <div className="form-group">
                  <label>City</label>
                  <input
                    value={newCust.city}
                    onChange={(e) => setNewCust({ ...newCust, city: e.target.value })}
                  />
                </div>
                <div className="form-group">
                  <label>Date of Birth (Must be 18+)</label>
                  <input
                    type="date"
                    value={newCust.dob}
                    onChange={(e) => setNewCust({ ...newCust, dob: e.target.value })}
                    required
                  />
                </div>
                <div className="form-group" style={{ display: "flex", alignItems: "flex-end" }}>
                  <button type="submit" className="btn btn-primary">
                    + Add Customer
                  </button>
                </div>
              </form>
            </div>

            <div className="card">
              <h3>All Registered Customers ({customers.length})</h3>
              <table>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Name</th>
                    <th>Phone</th>
                    <th>Email</th>
                    <th>City</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {customers.map((c) => (
                    <tr key={c.customer_id}>
                      <td>#{c.customer_id}</td>
                      <td><strong>{c.name}</strong></td>
                      <td>{c.phone}</td>
                      <td>{c.email || "—"}</td>
                      <td>{c.city}</td>
                      <td>
                        <button
                          className="btn btn-danger btn-sm"
                          onClick={() => handleDeleteCustomer(c.customer_id)}
                        >
                          Delete
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        {/* TAB 3: ACCOUNTS & DEPOSIT/WITHDRAW */}
        {activeTab === "accounts" && (
          <>
            <div className="two-col">
              <div className="card">
                <h3>Deposit (Credit) or Withdraw (Debit)</h3>
                <form onSubmit={handleMoneyOperation}>
                  <div className="form-group">
                    <label>Account Number</label>
                    <select
                      value={moneyForm.account_no}
                      onChange={(e) => setMoneyForm({ ...moneyForm, account_no: Number(e.target.value) })}
                    >
                      {visibleAccounts.map((a) => (
                        <option key={a.account_no} value={a.account_no}>
                          #{a.account_no} — {a.customer_name} (₹{a.balance.toLocaleString()}) [{a.status}]
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="form-group">
                    <label>Operation</label>
                    <select
                      value={moneyForm.type}
                      onChange={(e) => setMoneyForm({ ...moneyForm, type: e.target.value })}
                    >
                      <option value="credit">CREDIT (Deposit Money)</option>
                      <option value="debit">DEBIT (Withdraw Money)</option>
                    </select>
                  </div>
                  <div className="form-group">
                    <label>Amount (₹)</label>
                    <input
                      type="number"
                      value={moneyForm.amount}
                      onChange={(e) => setMoneyForm({ ...moneyForm, amount: e.target.value })}
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label>Description</label>
                    <input
                      value={moneyForm.description}
                      onChange={(e) => setMoneyForm({ ...moneyForm, description: e.target.value })}
                    />
                  </div>
                  <button type="submit" className="btn btn-success">
                    Submit Transaction
                  </button>
                </form>
              </div>

              {user.role === "staff" && (
                <div className="card">
                  <h3>Open New Bank Account</h3>
                  <form onSubmit={handleOpenAccount}>
                    <div className="form-group">
                      <label>Customer</label>
                      <select
                        value={newAcc.customer_id}
                        onChange={(e) => setNewAcc({ ...newAcc, customer_id: e.target.value })}
                      >
                        {customers.map((c) => (
                          <option key={c.customer_id} value={c.customer_id}>
                            #{c.customer_id} — {c.name}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="form-group">
                      <label>Branch</label>
                      <select
                        value={newAcc.branch_id}
                        onChange={(e) => setNewAcc({ ...newAcc, branch_id: e.target.value })}
                      >
                        {branchTotals.map((b) => (
                          <option key={b.branch_id} value={b.branch_id}>
                            #{b.branch_id} — {b.branch_name} ({b.city})
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="form-group">
                      <label>Account Type</label>
                      <select
                        value={newAcc.account_type}
                        onChange={(e) => setNewAcc({ ...newAcc, account_type: e.target.value })}
                      >
                        <option value="SAVINGS">SAVINGS</option>
                        <option value="CURRENT">CURRENT</option>
                      </select>
                    </div>
                    <div className="form-group">
                      <label>Opening Deposit (₹)</label>
                      <input
                        type="number"
                        value={newAcc.opening_deposit}
                        onChange={(e) => setNewAcc({ ...newAcc, opening_deposit: e.target.value })}
                      />
                    </div>
                    <button type="submit" className="btn btn-primary">
                      + Open Account
                    </button>
                  </form>
                </div>
              )}
            </div>

            <div className="card">
              <h3>Accounts Overview (from SQL View: account_summary)</h3>
              <table>
                <thead>
                  <tr>
                    <th>Account #</th>
                    <th>Customer</th>
                    <th>Branch</th>
                    <th>Type</th>
                    <th>Balance</th>
                    <th>Status</th>
                    {user.role === "staff" && <th>Controls</th>}
                  </tr>
                </thead>
                <tbody>
                  {visibleAccounts.map((a) => (
                    <tr key={a.account_no}>
                      <td><strong>#{a.account_no}</strong></td>
                      <td>{a.customer_name}</td>
                      <td>{a.branch_name}</td>
                      <td>{a.account_type}</td>
                      <td><strong>₹{a.balance.toLocaleString()}</strong></td>
                      <td>
                        <span className={`badge badge-${a.status}`}>{a.status}</span>
                      </td>
                      {user.role === "staff" && (
                        <td>
                          {a.status === "ACTIVE" ? (
                            <button
                              className="btn btn-danger btn-sm"
                              onClick={() => handleStatusChange(a.account_no, "FROZEN")}
                            >
                              Freeze
                            </button>
                          ) : (
                            <button
                              className="btn btn-success btn-sm"
                              onClick={() => handleStatusChange(a.account_no, "ACTIVE")}
                            >
                              Activate
                            </button>
                          )}
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        {/* TAB 4: TRANSFERS */}
        {activeTab === "transfers" && (
          <div className="card" style={{ maxWidth: "560px" }}>
            <h3>Transfer Money Between Accounts (Atomic BEGIN / COMMIT / ROLLBACK)</h3>
            <form onSubmit={handleTransfer}>
              <div className="form-group">
                <label>From Account (Sender)</label>
                <select
                  value={transferForm.from_account}
                  onChange={(e) => setTransferForm({ ...transferForm, from_account: Number(e.target.value) })}
                >
                  {visibleAccounts.map((a) => (
                    <option key={a.account_no} value={a.account_no}>
                      #{a.account_no} — {a.customer_name} (₹{a.balance.toLocaleString()}) [{a.status}]
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label>To Account (Receiver)</label>
                <select
                  value={transferForm.to_account}
                  onChange={(e) => setTransferForm({ ...transferForm, to_account: Number(e.target.value) })}
                >
                  {accountsList.map((a) => (
                    <option key={a.account_no} value={a.account_no}>
                      #{a.account_no} — {a.customer_name} (₹{a.balance.toLocaleString()}) [{a.status}]
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label>Amount (₹)</label>
                <input
                  type="number"
                  value={transferForm.amount}
                  onChange={(e) => setTransferForm({ ...transferForm, amount: e.target.value })}
                  required
                />
              </div>
              <button type="submit" className="btn btn-primary">
                Transfer Funds Now
              </button>
            </form>
          </div>
        )}

        {/* TAB 5: STATEMENTS & AUDIT LOG */}
        {activeTab === "statements" && (
          <>
            <div className="card">
              <div style={{ display: "flex", gap: "12px", alignItems: "center", marginBottom: "16px" }}>
                <label style={{ fontWeight: 600 }}>Select Account:</label>
                <select
                  style={{ maxWidth: "360px" }}
                  value={selectedAccNo}
                  onChange={(e) => {
                    setSelectedAccNo(e.target.value);
                    loadStatementAndAudit(e.target.value);
                  }}
                >
                  {visibleAccounts.map((a) => (
                    <option key={a.account_no} value={a.account_no}>
                      #{a.account_no} — {a.customer_name} ({a.branch_name})
                    </option>
                  ))}
                </select>
              </div>

              {statement && (
                <>
                  <p style={{ marginBottom: "14px", color: "#475569" }}>
                    <strong>Holder:</strong> {statement.customer_name} | <strong>Branch:</strong> {statement.branch} |{" "}
                    <strong>Total Credit:</strong> ₹{statement.total_credit.toLocaleString()} |{" "}
                    <strong>Total Debit:</strong> ₹{statement.total_debit.toLocaleString()}
                  </p>
                  <table>
                    <thead>
                      <tr>
                        <th>Txn ID</th>
                        <th>Date</th>
                        <th>Type</th>
                        <th>Description</th>
                        <th>Amount</th>
                        <th>Running Balance (Window SUM)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {statement.transactions.map((t) => (
                        <tr key={t.txn_id}>
                          <td>#{t.txn_id}</td>
                          <td>{new Date(t.date).toLocaleString()}</td>
                          <td>
                            <span className={`badge badge-${t.type}`}>{t.type}</span>
                          </td>
                          <td>{t.description}</td>
                          <td>₹{t.amount.toLocaleString()}</td>
                          <td><strong>₹{t.running_balance.toLocaleString()}</strong></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </>
              )}
            </div>

            <div className="card">
              <h3>Automatic Trigger Audit Log (trg_balance_audit)</h3>
              {auditLogs.length === 0 ? (
                <p style={{ color: "#64748b" }}>
                  No balance updates recorded yet for Account #{selectedAccNo}. Perform a credit, debit, or transfer to see the SQLite trigger log it automatically!
                </p>
              ) : (
                <table>
                  <thead>
                    <tr>
                      <th>Log ID</th>
                      <th>Account #</th>
                      <th>Old Balance</th>
                      <th>New Balance</th>
                      <th>Changed At</th>
                    </tr>
                  </thead>
                  <tbody>
                    {auditLogs.map((log) => (
                      <tr key={log.log_id}>
                        <td>#{log.log_id}</td>
                        <td>#{log.account_no}</td>
                        <td>₹{log.old_balance.toLocaleString()}</td>
                        <td><strong>₹{log.new_balance.toLocaleString()}</strong></td>
                        <td>{log.changed_at}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </>
        )}
      </main>
    </div>
  );
}