/** Shown for console addresses that don't exist. */
export default function Pending({ title }: { title: string }) {
  return (
    <>
      <div className="page-head"><div><h1>{title}</h1></div></div>
      <div className="card"><p>There’s nothing at this address. Use the menu to find what you need.</p></div>
    </>
  )
}
