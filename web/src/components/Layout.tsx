import type { ReactNode } from "react";
import { useCompare } from "../lib/compare";
import { useData } from "../lib/data";
import { thaiDate, thaiDateTime } from "../lib/format";
import { href, type Route } from "../lib/route";
import type { Meta } from "../types/data";

export function Layout({ route, children }: { route: Route; children: ReactNode }) {
  const meta = useData<Meta>("meta.json");
  const compare = useCompare();
  const tab = (page: Route["page"], label: string, to: string) => (
    <a href={to} className={route.page === page ? "active" : undefined} aria-current={route.page === page ? "page" : undefined}>
      {label}
    </a>
  );

  return (
    <>
      <header className="site-header">
        <div className="wrap header-row">
          <a href="#/" className="brand">กองทุนรวมไทย <span>Fund Dashboard</span></a>
          <nav aria-label="เมนูหลัก">
            {tab("home", "ตารางกองทุน", "#/")}
            {tab("risk", "ความเสี่ยง-ผลตอบแทน", "#/risk")}
            {tab("compare", `เทียบกองทุน${compare.length ? ` (${compare.length})` : ""}`, href({ page: "compare", ids: compare }))}
          </nav>
        </div>
        <div className="wrap updated" aria-live="polite">
          {meta.data ? (
            <>ข้อมูล NAV ล่าสุด ณ วันที่ <strong>{thaiDate(meta.data.data_date)}</strong>
              {" "}· อัปเดตเมื่อ {thaiDateTime(meta.data.updated_at)}</>
          ) : meta.error ? "ไม่พบข้อมูลวันที่อัปเดต" : "กำลังโหลด…"}
        </div>
      </header>
      <main className="wrap">{children}</main>
      <footer className="site-footer">
        <div className="wrap">
          <p>
            ข้อมูลมาจาก <a href="https://www.finnomena.com" target="_blank" rel="noopener noreferrer">Finnomena</a>{" "}
            รวบรวมอัตโนมัติเพื่อการศึกษาเท่านั้น <strong>ไม่ใช่คำแนะนำการลงทุน</strong>{" "}
            ผลการดำเนินงานในอดีตมิได้เป็นสิ่งยืนยันถึงผลการดำเนินงานในอนาคต
            ผู้ลงทุนควรศึกษาหนังสือชี้ชวนก่อนตัดสินใจลงทุน
          </p>
          <p className="muted">เว็บไซต์นี้ไม่มีส่วนเกี่ยวข้องกับ Finnomena · ข้อมูลอาจคลาดเคลื่อนหรือล่าช้า</p>
        </div>
      </footer>
    </>
  );
}

export function Status({ loading, error, children }: { loading: boolean; error: string | null; children: ReactNode }) {
  if (error) return <p className="notice error">โหลดข้อมูลไม่สำเร็จ ({error}) ลองรีเฟรชหน้าอีกครั้ง</p>;
  if (loading) return <p className="notice">กำลังโหลดข้อมูล…</p>;
  return <>{children}</>;
}
