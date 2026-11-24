export default function Notice({ tone = 'warn', children }) {
  const className = tone === 'bad' ? 'notice bad' : tone === 'good' ? 'notice good' : 'notice';
  return (
    <div className={className} role={tone === 'bad' ? 'alert' : 'status'}>
      {children}
    </div>
  );
}
