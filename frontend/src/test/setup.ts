import '@testing-library/jest-dom/vitest';
import '../i18n';

import { cleanup, configure } from '@testing-library/react';
import { afterEach } from 'vitest';

afterEach(() => cleanup());

// jsdom does not implement scrolling; the router calls it on navigation.
window.scrollTo = () => {};

// Role queries over the full app shell are slow in jsdom; allow more time.
configure({ asyncUtilTimeout: 4000 });
