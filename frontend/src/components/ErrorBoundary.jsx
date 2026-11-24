import { Component } from 'react';

// Um dado inesperado nao pode derrubar o ecra inteiro: mostra o erro e permite continuar.
export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  render() {
    if (this.state.error) {
      const message = String(this.state.error?.message ?? this.state.error ?? 'Erro desconhecido');
      return (
        <div className="panel error" role="alert">
          <h2>Algo correu mal neste ecra</h2>
          <p>{message}</p>
          <button type="button" onClick={() => this.setState({ error: null })}>
            Tentar novamente
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
