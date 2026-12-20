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
import { ComingSoonPage, NotFoundPage } from './pages/Pages';

const PUBLIC_PATHS = ['/login', '/forgot-password', '/reset-password', '/privacy', '/terms'];

/** Signed-out pages render on their own; everything else inside the signed-in shell. */
function Root() {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  return PUBLIC_PATHS.includes(pathname) ? <Outlet /> : <AppShell />;
}

const rootRoute = createRootRoute({ component: Root, notFoundComponent: NotFoundPage });

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  component: lazyRouteComponent(() => import('./pages/reports/DashboardPage'), 'DashboardPage'),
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
  createRoute({
    getParentRoute: () => rootRoute,
    path: '/privacy',
    component: lazyRouteComponent(() => import('./pages/operations/LegalPages'), 'PrivacyPage'),
  }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: '/terms',
    component: lazyRouteComponent(() => import('./pages/operations/LegalPages'), 'TermsPage'),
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
  '/families': lazyRouteComponent(() => import('./pages/families/FamiliesPage'), 'FamiliesPage'),
  '/masters/member-search': lazyRouteComponent(
    () => import('./pages/families/MemberSearchPage'),
    'MemberSearchPage',
  ),
  '/settings/data-requests': lazyRouteComponent(
    () => import('./pages/families/DataRequestsPage'),
    'DataRequestsPage',
  ),
  '/accounts/heads': lazyRouteComponent(() => import('./pages/accounts/HeadsPage'), 'HeadsPage'),
  '/accounts/income': lazyRouteComponent(
    () => import('./pages/accounts/VouchersPage'),
    'IncomePage',
  ),
  '/accounts/expense': lazyRouteComponent(
    () => import('./pages/accounts/VouchersPage'),
    'ExpensePage',
  ),
  '/reports': lazyRouteComponent(() => import('./pages/reports/ReportsPage'), 'ReportsPage'),
  '/audit-log': lazyRouteComponent(() => import('./pages/operations/AuditLogPage'), 'AuditLogPage'),
  '/settings/backup': lazyRouteComponent(
    () => import('./pages/operations/BackupPage'),
    'BackupPage',
  ),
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

// Pages below a menu item (not in the menu themselves).
const subRoutes = [
  createRoute({
    getParentRoute: () => rootRoute,
    path: '/families/new',
    component: lazyRouteComponent(() => import('./pages/families/FamiliesPage'), 'FamilyNewPage'),
  }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: '/families/$familyId',
    component: lazyRouteComponent(
      () => import('./pages/families/FamilyDetailPage'),
      'FamilyDetailPage',
    ),
  }),
];

const routeTree = rootRoute.addChildren([indexRoute, ...publicRoutes, ...pageRoutes, ...subRoutes]);

export function buildRouter(history?: Parameters<typeof createRouter>[0]['history']) {
  return createRouter({ routeTree, history, defaultPreload: 'intent' });
}

export const router = buildRouter();

declare module '@tanstack/react-router' {
  interface Register {
    router: typeof router;
  }
}
