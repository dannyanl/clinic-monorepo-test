import { Component, type ReactNode } from "react";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
}

export default class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, error: null };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, info: { componentStack: string }) {
    console.error("[ErrorBoundary]", error, info.componentStack);
  }

  handleReset = () => {
    this.setState({ hasError: false, error: null });
    window.location.href = "/dashboard";
  };

  render() {
    if (this.state.hasError) {
      return (
        <div role="alert" aria-live="assertive" className="flex flex-col items-center justify-center min-h-screen p-8 text-center bg-ink-50">
          <div className="w-20 h-20 rounded-2xl bg-rose-100 grid place-items-center mb-6 shadow">
            <span className="text-4xl">⚠️</span>
          </div>
          <h1 className="text-2xl font-extrabold mb-2 text-ink-900">
            Algo salió mal
          </h1>
          <p className="text-ink-500 text-sm mb-1 max-w-sm">
            La aplicación encontró un problema inesperado y no pudo completar esta pantalla.
          </p>
          <p className="text-ink-400 text-xs mb-6 max-w-sm">
            Si el problema persiste, recargá la página o contactá soporte.
          </p>
          <div className="flex gap-3">
            <button
              onClick={() => window.location.reload()}
              className="px-4 py-2 rounded-xl bg-ink-100 text-ink-700 text-sm font-semibold hover:bg-ink-200 transition"
            >
              Recargar página
            </button>
            <button
              onClick={this.handleReset}
              className="px-4 py-2 rounded-xl bg-brand-600 text-white text-sm font-semibold hover:bg-brand-700 transition"
            >
              Ir al Dashboard
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
