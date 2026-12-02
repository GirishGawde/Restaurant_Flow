/**
 * frontend/cashier/CashierApp.jsx
 * Owner: Sakshi (Module 4 - Cashier and Billing)
 *
 * Main Interactive Website Container for the Cashier Screens.
 * Features an integrated wireframe switcher to preview, test, and demonstrate:
 * - Screen 13: Bill and Payment
 * - Screen 14: Split Bill (Equal, By Item, Custom)
 * - Screen 14.1: Split mismatch (Confirm button disabled)
 * - Screen 15: Payment Confirmation (receipt, Print receipt, Email receipt simulated)
 * - Screen 15.1: Bill already closed (HTTP 409 double-close conflict blocked)
 */

import React, { useState, useEffect, useCallback } from "react";
import { useParams, useLocation, useNavigate } from "react-router-dom";
import BillPayment from "./BillPayment";
import SplitBill from "./SplitBill";
import PaymentConfirmation from "./PaymentConfirmation";
import OpenBills from "./OpenBills";
import {
  fetchBill,
  recordPayment,
  confirmSplitPayment,
  setSimulatedClosedState,
  resetMockBill,
} from "./cashierApi";
import "./cashier.css";

const USE_MOCKS = import.meta.env.VITE_USE_MOCKS !== "false";

export function CashierApp() {
  const { orderId, id, billId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();

  const routeTargetId = orderId || id || billId || null;
  const isSplitRoute = location.pathname.includes("/split");
  const isReceiptRoute = location.pathname.includes("/receipt");

  // Default to Open Bills list in real DB mode when no specific order/bill ID is in URL
  const [activeScreen, setActiveScreen] = useState(() => {
    if (isReceiptRoute) return "screen15";
    if (isSplitRoute) return "screen14";
    if (routeTargetId) return "screen13";
    return USE_MOCKS ? "screen13" : "open_bills";
  });
  const [activeTargetId, setActiveTargetId] = useState(routeTargetId || (USE_MOCKS ? 1042 : null));
  const [bill, setBill] = useState(null);
  const [loading, setLoading] = useState(true);
  const [notification, setNotification] = useState(null);

  // Load bill data for the given order/bill ID
  const loadBill = useCallback(async (targetId = activeTargetId) => {
    if (!targetId) {
      setBill(null);
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const data = await fetchBill(targetId);
      setBill(data);
      setActiveTargetId(targetId);
    } catch (err) {
      setNotification({ msg: err.message || "Failed to load bill.", type: "danger" });
    } finally {
      setLoading(false);
    }
  }, [activeTargetId]);

  useEffect(() => {
    if (routeTargetId) {
      setActiveTargetId(routeTargetId);
      if (isReceiptRoute) setActiveScreen("screen15");
      else if (isSplitRoute) setActiveScreen("screen14");
      else setActiveScreen("screen13");
      loadBill(routeTargetId);
    } else if (USE_MOCKS) {
      loadBill(1042);
    } else {
      setLoading(false);
    }
  }, [routeTargetId, isReceiptRoute, isSplitRoute]);

  const showNotification = (msg, type = "info") => {
    setNotification({ msg, type });
    setTimeout(() => setNotification(null), 3500);
  };

  // Handler: Single payment from Screen 13
  const handlePayAndClose = async (paymentDetails) => {
    try {
      const res = await recordPayment(bill.bill_id, paymentDetails);
      if (res?.bill) {
        setBill(res.bill);
      } else {
        await loadBill(bill.bill_id);
      }
      setActiveScreen("screen15");
      showNotification("Payment processed successfully! Order closed & table marked for cleaning.", "success");
    } catch (err) {
      if (err.status === 409 || err.code === "ALREADY_PAID") {
        setActiveScreen("screen15_1");
        showNotification(err.message, "danger");
      } else {
        showNotification(err.message || "Payment failed.", "danger");
      }
    }
  };

  // Handler: Split payment from Screen 14
  const handleConfirmSplit = async (payers) => {
    try {
      const res = await confirmSplitPayment(bill.bill_id, payers);
      if (res?.bill) {
        setBill(res.bill);
      } else {
        await loadBill(bill.bill_id);
      }
      setActiveScreen("screen15");
      showNotification("Split payments settled successfully! Order closed & table marked for cleaning.", "success");
    } catch (err) {
      if (err.status === 409) {
        showNotification(err.message, "danger");
      }
      throw err;
    }
  };

  // Helper: Force 409 Conflict Simulation
  const handleSimulate409 = () => {
    setSimulatedClosedState(true);
    loadBill();
    setActiveScreen("screen15_1");
    showNotification("HTTP 409 Conflict: Double-close prevented by database row lock.", "danger");
  };

  // Helper: Reset mock data
  const handleReset = () => {
    resetMockBill();
    loadBill();
    setActiveScreen("screen13");
    showNotification("Bill reset to initial open state (T-02 • Order #1042).", "info");
  };

  if (loading) {
    return (
      <div style={{ padding: "48px", textAlign: "center", fontFamily: "sans-serif", color: "#6B6860" }}>
        Loading Cashier...
      </div>
    );
  }

  return (
    <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}>
      {/* Top Wireframe Navigation & State Switcher Bar */}
      <div className="cashier-wireframe-switcher">
        <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          <strong style={{ color: "#FFF" }}>Cashier Navigation:</strong>
          <button
            type="button"
            className={`cashier-switcher-btn ${activeScreen === "open_bills" ? "active" : ""}`}
            onClick={() => {
              setActiveScreen("open_bills");
              navigate("/cashier/bills");
            }}
          >
            Open Bills List
          </button>
          {bill && (
            <>
              <button
                type="button"
                className={`cashier-switcher-btn ${activeScreen === "screen13" ? "active" : ""}`}
                onClick={() => setActiveScreen("screen13")}
              >
                Bill &amp; Pay
              </button>
              <button
                type="button"
                className={`cashier-switcher-btn ${activeScreen === "screen14" ? "active" : ""}`}
                onClick={() => setActiveScreen("screen14")}
              >
                Split Bill
              </button>
              <button
                type="button"
                className={`cashier-switcher-btn ${activeScreen === "screen15" ? "active" : ""}`}
                onClick={() => setActiveScreen("screen15")}
              >
                Receipt
              </button>
            </>
          )}
        </div>

        {USE_MOCKS && (
          <button
            type="button"
            onClick={handleReset}
            style={{
              background: "none",
              border: "1px solid #6C757D",
              color: "#ADB5BD",
              borderRadius: "4px",
              padding: "4px 8px",
              fontSize: "0.75rem",
              cursor: "pointer",
            }}
          >
            Reset Demo State
          </button>
        )}
      </div>

      {/* Floating Notification */}
      {notification && (
        <div
          style={{
            position: "fixed",
            top: "60px",
            right: "24px",
            zIndex: 9999,
            padding: "10px 16px",
            borderRadius: "6px",
            backgroundColor:
              notification.type === "danger"
                ? "var(--cashier-danger)"
                : notification.type === "success"
                ? "var(--cashier-primary)"
                : "#333",
            color: "#FFF",
            fontSize: "0.85rem",
            fontWeight: 600,
            boxShadow: "0 4px 12px rgba(0,0,0,0.15)",
          }}
        >
          {notification.msg}
        </div>
      )}

      {/* Active Screen View */}
      <div style={{ flex: 1 }}>
        {activeScreen === "screen13" && bill && (
          <BillPayment
            bill={bill}
            onNavigateToSplit={() => setActiveScreen("screen14")}
            onPayAndClose={handlePayAndClose}
            onBackToOrders={() => {
              setActiveScreen("open_bills");
              navigate("/cashier/bills");
            }}
            onSimulate409={USE_MOCKS ? handleSimulate409 : null}
          />
        )}

        {activeScreen === "screen14" && bill && (
          <SplitBill
            bill={bill}
            initialMismatch={false}
            onConfirmSplit={handleConfirmSplit}
            onBackToBill={() => setActiveScreen("screen13")}
          />
        )}

        {activeScreen === "screen14_1" && bill && (
          <SplitBill
            bill={bill}
            initialMismatch={true}
            onConfirmSplit={handleConfirmSplit}
            onBackToBill={() => setActiveScreen("screen13")}
          />
        )}

        {activeScreen === "screen15" && bill && (
          <PaymentConfirmation
            bill={bill}
            isAlreadyClosed={false}
            onBackToOrders={() => {
              setActiveScreen("open_bills");
              navigate("/cashier/bills");
            }}
            onToggleState={() => setActiveScreen("screen15_1")}
          />
        )}

        {activeScreen === "screen15_1" && bill && (
          <PaymentConfirmation
            bill={bill}
            isAlreadyClosed={true}
            onBackToOrders={() => {
              setActiveScreen("open_bills");
              navigate("/cashier/bills");
            }}
            onToggleState={() => setActiveScreen("screen15")}
          />
        )}

        {(activeScreen === "open_bills" || !bill) && (
          <OpenBills
            onSelectBill={(selectedOrderId) => {
              loadBill(selectedOrderId);
              setActiveScreen("screen13");
              navigate(`/cashier/bills/${selectedOrderId}`);
            }}
          />
        )}
      </div>
    </div>
  );
}

export default CashierApp;
