import { useEffect } from "react";
import { useOrders } from "../state/store";
import { formatDate } from "../lib/dates";

export function OrderList() {
  const { orders, loading, refresh } = useOrders();
  useEffect(() => { void refresh(); }, [refresh]);
  if (loading) return <p className="text-sm text-slate-500">Loading orders…</p>;
  return (
    <ul className="divide-y rounded-xl border">
      {orders.map((order) => (
        <li key={order.id} className="flex justify-between p-3">
          <span>{formatDate(order.createdAt)}</span>
          <span className="tabular-nums">{(order.total / 100).toFixed(2)}</span>
        </li>
      ))}
    </ul>
  );
}
