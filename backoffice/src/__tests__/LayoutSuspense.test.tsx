import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ThemeProvider } from '../context/ThemeContext';
import { DensityProvider } from '../context/DensityContext';
import { SidebarProvider } from '../context/SidebarContext';
import { ToastProvider } from '../context/ToastContext';
import { MainLayout } from '../components/layout/MainLayout';
import { AdminLayout } from '../components/layout/AdminLayout';
import { useAuthStore } from '../stores/authStore';
import { useTenantStore } from '../stores/tenantStore';

const createDeferred = () => {
  let resolve!: (mod: { default: React.ComponentType }) => void;
  const promise = new Promise<{ default: React.ComponentType }>((res) => {
    resolve = res;
  });
  return { promise, resolve };
};

const renderWithProviders = (node: React.ReactNode, initialEntry = '/') => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <DensityProvider>
          <SidebarProvider>
            <ToastProvider>
              <MemoryRouter initialEntries={[initialEntry]}>{node}</MemoryRouter>
            </ToastProvider>
          </SidebarProvider>
        </DensityProvider>
      </ThemeProvider>
    </QueryClientProvider>
  );
};

describe('Persistent layout Suspense boundaries', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    Object.defineProperty(window, 'matchMedia', {
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: false,
        media: query,
        onchange: null,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      })),
    });
    useAuthStore.setState({
      user: {
        id: 'u-1',
        username: 'owner_test',
        email: 'owner@test.bj',
        full_name: 'Owner Test',
        role: 'owner',
        permissions: [],
        has_pin: false,
      },
      token: 'tok',
      isAuthenticated: true,
      isPinLocked: false,
    });
    useTenantStore.setState({
      boutiques: [],
      currentBoutique: null,
      magasins: [],
      currentMagasin: null,
      isConsolidatedView: false,
      showMagasinPrompt: false,
      currentPlan: null,
      upgradeModalOpen: false,
      upgradeModalData: null,
      initTenant: vi.fn().mockResolvedValue(undefined),
      resetTenant: vi.fn(),
    });
  });

  it('keeps MainLayout sidebar and header mounted while lazy child route suspends', async () => {
    const deferred = createDeferred();
    const LazyChild = React.lazy(() => deferred.promise);

    renderWithProviders(
      <Routes>
        <Route path="/" element={<MainLayout />}>
          <Route index element={<LazyChild />} />
        </Route>
      </Routes>
    );

    expect(screen.getByTestId('page-content-skeleton')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Accueil/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Produits & Stocks/i })).toBeInTheDocument();
    expect(screen.queryByText('Chargement...')).not.toBeInTheDocument();

    deferred.resolve({
      default: () => <div data-testid="loaded-main-child">Contenu chargé</div>,
    });

    await waitFor(() => {
      expect(screen.getByTestId('loaded-main-child')).toBeInTheDocument();
    });
    expect(screen.queryByTestId('page-content-skeleton')).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Accueil/i })).toBeInTheDocument();
  });

  it('keeps AdminLayout sidebar and header mounted while lazy child route suspends', async () => {
    useAuthStore.setState({
      user: {
        id: 'sa-1',
        username: 'superadmin',
        email: 'sa@test.bj',
        full_name: 'Super Admin',
        role: 'superadmin',
        permissions: ['*'],
        has_pin: false,
      },
    });
    const deferred = createDeferred();
    const LazyAdminChild = React.lazy(() => deferred.promise);

    renderWithProviders(
      <Routes>
        <Route path="/admin" element={<AdminLayout />}>
          <Route index element={<LazyAdminChild />} />
        </Route>
      </Routes>,
      '/admin'
    );

    expect(screen.getByTestId('page-content-skeleton')).toBeInTheDocument();
    expect(screen.getByText('Console Super-Admin TocManager')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /KPIs & Plateforme/i })).toBeInTheDocument();
    expect(screen.queryByText('Chargement...')).not.toBeInTheDocument();

    deferred.resolve({
      default: () => <div data-testid="loaded-admin-child">Admin chargé</div>,
    });

    await waitFor(() => {
      expect(screen.getByTestId('loaded-admin-child')).toBeInTheDocument();
    });
    expect(screen.queryByTestId('page-content-skeleton')).not.toBeInTheDocument();
    expect(screen.getByText('Console Super-Admin TocManager')).toBeInTheDocument();
  });
});
