import {
  createRootRoute,
  createRoute,
  createRouter,
  lazyRouteComponent,
  Outlet,
  useRouterState,
} from '@tanstack/react-router';

import { AppShell } from './components/layout/AppShell';
import { PAGE_MODULES } from './lib/menu';
import { ForgotPasswordPage, LoginPage, ResetPasswordPage } from './pages/AuthPages';
import { ComingSoonPage, DashboardPage, NotFoundPage } from './pages/Pages';

const PUBLIC_PATHS = ['/login', '/forgot-password', '/reset-password'];

/** Signed-out pages render on their own; everything else inside the signed-in shell. */
function Root() {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  return PUBLIC_PATHS.includes(pathname) ? <Outlet /> : <AppShell />;
}

const rootRoute = createRootRoute({ component: Root, notFoundComponent: NotFoundPage });

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  component: DashboardPage,
});

const publicRoutes = [
  createRoute({ getParentRoute: () => rootRoute, path: '/login', component: LoginPage }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: '/forgot-password',
    component: ForgotPasswordPage,
  }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: '/reset-password',
    component: ResetPasswordPage,
  }),
];

// Pages delivered so far, each loaded on first visit to keep the first download small.
// Every other menu page shows a "coming in module X" placeholder.
const BUILT: Record<string, ReturnType<typeof lazyRouteComponent>> = {
  '/sub-committees': lazyRouteComponent(
    () => import('./pages/SubCommitteesPage'),
    'SubCommitteesPage',
  ),
  '/masters/designations': lazyRouteComponent(
    () => import('./pages/masters/MastersPages'),
    'DesignationsPage',
  ),
  '/masters/areas': lazyRouteComponent(() => import('./pages/masters/MastersPages'), 'AreasPage'),
  '/masters/education': lazyRouteComponent(
    () => import('./pages/masters/MastersPages'),
    'EducationPage',
  ),
  '/masters/banks': lazyRouteComponent(() => import('./pages/masters/BanksPage'), 'BanksPage'),
  '/settings': lazyRouteComponent(() => import('./pages/SettingsPage'), 'SettingsPage'),
  '/settings/years': lazyRouteComponent(() => import('./pages/SettingsPage'), 'YearsPage'),
  '/profile': lazyRouteComponent(() => import('./pages/ProfilePage'), 'ProfilePage'),
  '/admin/users': lazyRouteComponent(() => import('./pages/UsersPage'), 'UsersPage'),
  '/admin/roles': lazyRouteComponent(() => import('./pages/RolesPage'), 'RolesPage'),
  '/admin/menus': lazyRouteComponent(() => import('./pages/MenusPage'), 'MenusPage'),
};

const pageRoutes = Object.keys(PAGE_MODULES).map((path) =>
  createRoute({ getParentRoute: () => rootRoute, path, component: BUILT[path] ?? ComingSoonPage }),
);

const routeTree = rootRoute.addChildren([indexRoute, ...publicRoutes, ...pageRoutes]);

export function buildRouter(history?: Parameters<typeof createRouter>[0]['history']) {
  return createRouter({ routeTree, history, defaultPreload: 'intent' });
}

export const router = buildRouter();

declare module '@tanstack/react-router' {
  interface Register {
    router: typeof router;
  }
}
