import { AppShell } from './components/layout/AppShell';
import { AppProvider, useApp } from './context/AppContext';
import { ThemeProvider } from './context/ThemeContext';
import { AlgorithmsHubPage } from './pages/AlgorithmsHubPage';
import { BenchmarkWorkspacePage } from './pages/BenchmarkWorkspacePage';
import { DatasetsPage } from './pages/DatasetsPage';
import { OverviewPage } from './pages/OverviewPage';
import { ResultsAnalysisPage } from './pages/ResultsAnalysisPage';
import { WelcomePage } from './pages/WelcomePage';

function WorkspaceRouter() {
  const { activeSection } = useApp();

  if (activeSection === 'welcome') {
    return <WelcomePage />;
  }

  return (
    <AppShell>
      {activeSection === 'overview' && <OverviewPage />}
      {activeSection === 'datasets' && <DatasetsPage />}
      {activeSection === 'algorithms' && <AlgorithmsHubPage />}
      {activeSection === 'benchmark' && <BenchmarkWorkspacePage />}
      {activeSection === 'results' && <ResultsAnalysisPage />}
    </AppShell>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <AppProvider>
        <WorkspaceRouter />
      </AppProvider>
    </ThemeProvider>
  );
}
