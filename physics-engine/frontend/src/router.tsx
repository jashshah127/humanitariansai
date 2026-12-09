import { lazy, Suspense } from "react";
import { createBrowserRouter, Outlet } from "react-router";
import LandingPage from "./pages/LandingPage.tsx";
import type { ComponentType } from "react";
import NotFoundPage from "./pages/NotFoundPage.tsx";
import PageLoading from "./pages/PageLoading.tsx";
import RouteErrorPage from "./pages/RouteErrorPage.tsx";
import { RequireAuth } from "./features/auth/RequireAuth.tsx";
// Loaded only when an admin opens it, so other users never download the dashboard or Chart.js.
const AdminDashboardPage = lazy(() => import("./features/admin-dashboard/AdminDashboardPage.tsx"));

/**
 * Loads a page's code only when the page is first opened, so visitors to the landing page
 * don't download the workspace, KaTeX, the diagrams or the admin pages.
 */
function lazyPage(load: () => Promise<{ default: ComponentType }>) {
  return async () => ({ Component: (await load()).default });
}

// "/" is the public landing page; "/app" is the workspace (see docs/frontend-ia.md).
// server.py serves index.html for page routes, so refreshing any page works when deployed.
export const router = createBrowserRouter([
  {
    // Catches a crash on any page below and shows RouteErrorPage instead.
    errorElement: <RouteErrorPage />,
    // Shown while the first page's code downloads (pages load on demand).
    HydrateFallback: PageLoading,
    children: [
      { path: "/", element: <LandingPage /> },
      { path: "/help", lazy: lazyPage(() => import("./pages/HelpPage.tsx")) },
      {
        // Every page below needs a sign-in: one RequireAuth for all of them.
        element: (
          <RequireAuth>
            <Outlet />
          </RequireAuth>
        ),
        children: [
          {
            path: "/app",
            lazy: lazyPage(() => import("./features/workspace/WorkspacePage.tsx")),
          },
          {
            path: "/app/history",
            lazy: lazyPage(() => import("./features/problem-log/ProblemLogPage.tsx")),
          },
          {
            path: "/app/history/:id",
            lazy: lazyPage(() => import("./features/problem-log/ProblemLogDetailPage.tsx")),
          },
          {
            path: "/app/admin",
            element: (
              <RequireAuth>
                <Suspense fallback={<p>Loading…</p>}>
                  <AdminDashboardPage />
                </Suspense>
              </RequireAuth>
            ),
          },
        ],
      },
      { path: "/login", lazy: lazyPage(() => import("./features/auth/LoginPage.tsx")) },
      { path: "/signup", lazy: lazyPage(() => import("./features/auth/SignupPage.tsx")) },
      {
        path: "/reset-password",
        lazy: lazyPage(() => import("./features/auth/ResetPasswordPage.tsx")),
      },
      // Internal design preview: development only. The production build drops it entirely.
      ...(import.meta.env.DEV
        ? [{ path: "/design", lazy: lazyPage(() => import("./pages/DesignPreviewPage.tsx")) }]
        : []),
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);
