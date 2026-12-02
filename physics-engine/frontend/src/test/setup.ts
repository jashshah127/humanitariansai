import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// Tests never talk to a real Supabase project, whatever frontend/.env.local says.
vi.stubEnv("VITE_SUPABASE_URL", "");
vi.stubEnv("VITE_SUPABASE_PUBLISHABLE_KEY", "");
vi.stubEnv("VITE_HISTORY_SOURCE", "");

afterEach(() => cleanup());
