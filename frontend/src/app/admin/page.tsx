import type { Metadata } from "next";

import { AdminConsole } from "@/features/admin/admin-console";

export const metadata: Metadata = {
  title: "MARICO · Sales operations",
  description: "Call queue, live session, callbacks, orders, compliance and data quality.",
};

export default function AdminPage() {
  return <AdminConsole />;
}
