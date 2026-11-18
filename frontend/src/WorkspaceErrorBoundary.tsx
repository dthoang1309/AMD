import { Component, type ReactNode } from 'react';

export default class WorkspaceErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (this.state.failed) {
      return <main className="workspace-recovery" role="alert" translate="no">
        <h1>Let's reopen your workspace.</h1>
        <p>The page could not update. Reload to recover any saved file and settings.</p>
        <p>If you submitted a document, processing may still be running.</p>
        <button className="primary-button" onClick={() => window.location.reload()}>Reload workspace</button>
      </main>;
    }
    return this.props.children;
  }
}
