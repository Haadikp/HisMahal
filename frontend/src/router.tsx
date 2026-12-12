import { createRootRoute, createRoute, createRouter } from '@tanstack/react-router';

import { AppShell } from './components/layout/AppShell';
import { ComingSoonPage, DashboardPage, NotFoundPage, placeholderPaths } from './pages/Pages';

const rootRoute = createRootRoute({ component: AppShell, notFoundComponent: NotFoundPage });

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  component: DashboardPage,
});

// Each menu page gets a route now; modules replace these placeholders with real pages.
const placeholderRoutes = placeholderPaths.map((path) =>
  createRoute({ getParentRoute: () => rootRoute, path, component: ComingSoonPage }),
);

const routeTree = rootRoute.addChildren([indexRoute, ...placeholderRoutes]);

export function buildRouter(history?: Parameters<typeof createRouter>[0]['history']) {
  return createRouter({ routeTree, history, defaultPreload: 'intent' });
}

export const router = buildRouter();

declare module '@tanstack/react-router' {
  interface Register {
    router: typeof router;
  }
}
