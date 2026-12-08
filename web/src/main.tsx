import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { Layout } from "./components/Layout";
import { useRoute } from "./lib/route";
import { Home } from "./pages/Home";
import "./styles.css";

// Chart pages pull in ECharts; load them on demand so the fund table opens fast.
const FundDetail = lazy(() => import("./pages/FundDetail").then((m) => ({ default: m.FundDetail })));
const RiskReturn = lazy(() => import("./pages/RiskReturn").then((m) => ({ default: m.RiskReturn })));
const Compare = lazy(() => import("./pages/Compare").then((m) => ({ default: m.Compare })));

function App() {
  const route = useRoute();
  return (
    <Layout route={route}>
      <Suspense fallback={<p className="notice">กำลังโหลด…</p>}>
        {route.page === "fund" ? <FundDetail key={route.id} id={route.id} />
          : route.page === "risk" ? <RiskReturn />
          : route.page === "compare" ? <Compare ids={route.ids} />
          : <Home />}
      </Suspense>
    </Layout>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
