// Messages d'erreur lisibles à partir des réponses de l'API FastAPI.

interface ValidationIssue {
  loc?: (string | number)[]
  msg?: string
}

/**
 * `detail` vaut une chaîne pour nos erreurs, ou une liste de problèmes pour une validation
 * refusée (HTTP 422). Renvoie null quand la réponse ne contient aucun détail exploitable.
 */
export function errorMessage(detail: unknown): string | null {
  if (typeof detail === 'string' && detail.trim()) return detail
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((issue: ValidationIssue) => {
        const field = (issue.loc ?? []).filter((part) => part !== 'body').join('.')
        return field ? `${field} : ${issue.msg ?? 'valeur invalide'}` : (issue.msg ?? '')
      })
      .filter(Boolean)
      .join(' · ')
  }
  return null
}
