import { createFileRoute, redirect } from '@tanstack/react-router'

// /local-business sin barrio → directorio de toda el área (slug "todos").
export const Route = createFileRoute('/local-business/')({
  beforeLoad: () => {
    throw redirect({ to: '/local-business/$barrio_slug', params: { barrio_slug: 'todos' }, replace: true })
  },
})
