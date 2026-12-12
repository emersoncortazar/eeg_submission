export function About() {
  const rows: [string, string][] = [
    ['GPU memory sizes and list prices', "Published. Lightning's public price list, read December 11, 2026."],
    ['Memory needed for a model and its users', 'Calculated. The working is under "Show the math".'],
    ['Speeds', 'Calculated estimates. Not yet measured on a real GPU.'],
    ['Inventory, partners, deals, free counts', 'Sample. Generated for the demo. None of it is Lightning data.'],
  ]
  return (
    <>
      <h1>What is real and what is sample</h1>
      <div className="scroll"><table>
        <thead><tr><th>What you see</th><th>Where it comes from</th></tr></thead>
        <tbody>{rows.map(([a, b]) => <tr key={a}><td>{a}</td><td>{b}</td></tr>)}</tbody>
      </table></div>
      <p className="muted">Measurements on a real GPU and the list of sources will be added here.</p>
    </>
  )
}
