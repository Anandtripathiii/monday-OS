import { Component, type ErrorInfo, type ReactNode } from "react";
import { logRendererError } from "../services/ipc";

interface Props {
  name: string;
  children: ReactNode;
}

interface State {
  error: Error | null;
}

export class PageBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    logRendererError(this.props.name, error.message, info.componentStack || "");
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <section className="card page-error" role="alert">
        <h2>{this.props.name} could not load</h2>
        <p>{error.message}</p>
        <button className="btn" onClick={() => this.setState({ error: null })}>Reload</button>
      </section>
    );
  }
}
