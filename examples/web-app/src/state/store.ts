import { create } from "zustand";
import { api } from "../lib/api";

export type Order = { id: string; total: number; createdAt: string };

type State = { orders: Order[]; loading: boolean; refresh: () => Promise<void> };

export const useOrders = create<State>((set) => ({
  orders: [],
  loading: false,
  refresh: async () => {
    set({ loading: true });
    const orders = await api<Order[]>("/orders");
    set({ orders, loading: false });
  },
}));
