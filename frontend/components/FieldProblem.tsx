/** Why a field was refused, under the field itself. The field points here with
 * `aria-describedby`, so a screen reader says it with the field's name. */
export default function FieldProblem({ id, message }: { id: string; message?: string }) {
  if (!message) return null;
  return (
    <p id={id} role="alert" className="mt-1 text-xs font-medium text-danger">
      {message}
    </p>
  );
}
