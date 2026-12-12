import { createRootRoute, createRoute, createRouter } from '@tanstack/react-router';

import { AppShell } from './components/layout/AppShell';
import { ComingSoonPage, DashboardPage, NotFoundPage, placeholderPaths } from './pages/Pages';
import { SettingsPage } from './pages/SettingsPage';
import { SubCommitteesPage } from './pages/SubCommitteesPage';

const rootRoute = createRootRoute({ component: AppShell, notFoundComponent: NotFoundPage });

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  component: DashboardPage,
});

// Pages delivered so far; every other menu page shows a "coming in module X" placeholder.
const BUILT: Record<string, () => React.JSX.Element> = {
  '/sub-committees': SubCommitteesPage,
  '/settings': SettingsPage,
};

const pageRoutes = placeholderPaths.map((path) =>
  createRoute({ getParentRoute: () => rootRoute, path, component: BUILT[path] ?? ComingSoonPage }),
);

const routeTree = rootRoute.addChildren([indexRoute, ...pageRoutes]);

export function buildRouter(history?: Parameters<typeof createRouter>[0]['history']) {
  return createRouter({ routeTree, history, defaultPreload: 'intent' });
}

export const router = buildRouter();

declare module '@tanstack/react-router' {
  interface Register {
    router: typeof router;
  }
}
