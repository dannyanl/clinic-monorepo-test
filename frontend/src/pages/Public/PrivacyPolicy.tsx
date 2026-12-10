import { ArrowLeft, Shield, Eye, Database, Globe, Trash2, Mail } from "lucide-react";
import { Link } from "react-router-dom";

const LAST_UPDATED = "7 de junio de 2026";
const PLATFORM = "Clinix Health Suite";
const COMPANY = "Clinix Health Technologies S.A.";
const CONTACT_EMAIL = "privacy@clinix.health";

export default function PrivacyPolicy() {
  return (
    <div className="min-h-screen bg-ink-50">
      <div className="max-w-4xl mx-auto px-4 py-10">
        {/* Header */}
        <div className="mb-8">
          <Link to="/" className="inline-flex items-center gap-2 text-sm text-ink-500 hover:text-brand-600 mb-6">
            <ArrowLeft className="w-4 h-4" /> Volver al inicio
          </Link>
          <div className="flex items-center gap-3 mb-2">
            <Shield className="w-7 h-7 text-brand-600" />
            <h1 className="text-3xl font-extrabold">Política de Privacidad</h1>
          </div>
          <p className="text-ink-500 text-sm">
            Última actualización: {LAST_UPDATED} · Plataforma: {PLATFORM}
          </p>
        </div>

        <div className="card space-y-8">
          {/* Key rights summary */}
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {[
              { icon: Eye, title: "Acceso", desc: "Podés ver todos los datos que tenemos sobre vos" },
              { icon: Database, title: "Portabilidad", desc: "Exportá tus datos en formato estándar cuando quieras" },
              { icon: Trash2, title: "Supresión", desc: "Solicitá el borrado de tus datos conforme a la ley" },
              { icon: Globe, title: "Aislamiento", desc: "Tus datos nunca se comparten entre clínicas" },
              { icon: Shield, title: "Cifrado", desc: "Datos en tránsito (TLS) y en reposo cifrados" },
              { icon: Mail, title: "Contacto", desc: `${CONTACT_EMAIL} — respuesta en 72 h hábiles` },
            ].map(({ icon: Icon, title, desc }) => (
              <div key={title} className="bg-brand-50 border border-brand-100 rounded-xl p-3 flex items-start gap-3">
                <Icon className="w-4 h-4 text-brand-600 flex-shrink-0 mt-0.5" />
                <div>
                  <div className="font-semibold text-sm text-brand-800">{title}</div>
                  <div className="text-xs text-brand-600">{desc}</div>
                </div>
              </div>
            ))}
          </div>

          <Section title="1. Responsable del tratamiento">
            <p>
              La institución de salud (clínica, consultorio o centro médico) que contrató el uso
              de <strong>{PLATFORM}</strong> es el Responsable del Tratamiento de los datos
              personales de sus pacientes y personal.
            </p>
            <p>
              <strong>{COMPANY}</strong> actúa como Encargado del Tratamiento, procesando datos
              únicamente según las instrucciones de la institución y en los términos del contrato
              de servicio. Para instalaciones en EE.UU., {COMPANY} actúa como Business Associate
              conforme a HIPAA.
            </p>
          </Section>

          <Section title="2. Datos que recopilamos">
            <div className="space-y-3">
              <div>
                <div className="font-semibold text-sm mb-1 text-ink-800">📋 Datos de identificación</div>
                <p>Nombre completo, número de documento (DNI/pasaporte/CI), fecha de nacimiento, sexo, dirección, teléfono, correo electrónico, foto de perfil (opcional).</p>
              </div>
              <div>
                <div className="font-semibold text-sm mb-1 text-ink-800">🏥 Datos de salud (sensibles)</div>
                <p>Historia clínica electrónica, diagnósticos, códigos CIE-10/CIE-11, prescripciones médicas, plan de tratamiento, estudios y resultados adjuntos, certificados médicos emitidos, información de cobertura médica/seguro.</p>
              </div>
              <div>
                <div className="font-semibold text-sm mb-1 text-ink-800">📅 Datos de gestión</div>
                <p>Historial de turnos (fecha, tipo, estado, médico asignado), registros de pagos, consentimientos firmados, preferencias de notificación.</p>
              </div>
              <div>
                <div className="font-semibold text-sm mb-1 text-ink-800">🔒 Datos técnicos (automáticos)</div>
                <p>Dirección IP, agente de usuario (navegador/OS), marca temporal de accesos, logs de auditoría PHI (quién accedió a qué registro y cuándo).</p>
              </div>
            </div>
          </Section>

          <Section title="3. Base legal del tratamiento">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr className="bg-ink-100">
                  <th className="text-left px-3 py-2 rounded-tl-lg">Tipo de dato</th>
                  <th className="text-left px-3 py-2 rounded-tr-lg">Base legal</th>
                </tr>
              </thead>
              <tbody>
                {[
                  ["Historia clínica y datos de salud", "Obligación legal (Ley 26.529 Argentina) + Consentimiento informado del paciente"],
                  ["Datos de identificación del paciente", "Ejecución del contrato (prestación del servicio de salud)"],
                  ["Prescripciones y certificados", "Obligación legal + Consentimiento del interesado"],
                  ["Datos de facturación", "Ejecución del contrato + Obligación legal fiscal"],
                  ["Logs de auditoría técnica", "Interés legítimo del responsable en materia de seguridad"],
                  ["Comunicaciones y recordatorios", "Consentimiento del interesado"],
                ].map(([tipo, base], i) => (
                  <tr key={i} className={i % 2 === 0 ? "bg-white" : "bg-ink-50"}>
                    <td className="px-3 py-2 border-t border-ink-100 font-medium">{tipo}</td>
                    <td className="px-3 py-2 border-t border-ink-100 text-ink-600">{base}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Section>

          <Section title="4. Finalidades del tratamiento">
            <ul className="list-disc list-inside space-y-1.5">
              <li>Prestación de servicios de salud: gestión de turnos, consultas y seguimiento clínico.</li>
              <li>Generación y archivo de documentación médica legalmente requerida (historias clínicas, recetas, certificados).</li>
              <li>Facturación y gestión de cobros por servicios prestados.</li>
              <li>Gestión de cobertura de obras sociales y seguros médicos.</li>
              <li>Envío de recordatorios de turnos y comunicaciones clínicas relevantes.</li>
              <li>Cumplimiento de obligaciones legales (informes a organismos reguladores, retención de datos médicos).</li>
              <li>Mantenimiento de registros de auditoría para garantizar la seguridad e integridad del sistema.</li>
              <li>Mejora del sistema (de forma completamente anonimizada y agregada, nunca a nivel individual).</li>
            </ul>
          </Section>

          <Section title="5. Aislamiento multi-tenant y privacidad entre clínicas">
            <div className="bg-emerald-50 border border-emerald-200 rounded-xl px-4 py-3 mb-3">
              <div className="font-semibold text-emerald-800 mb-1 flex items-center gap-1.5">
                <Shield className="w-4 h-4" /> Garantía de aislamiento
              </div>
              <p className="text-emerald-700 text-sm">
                Los datos de cada clínica están completamente aislados en el sistema. No existe ningún
                mecanismo por el cual un usuario de la Clínica A pueda acceder a datos de la Clínica B.
                Este aislamiento es técnico, no solo normativo.
              </p>
            </div>
            <ul className="list-disc list-inside space-y-1.5">
              <li>Cada clínica opera en su propio espacio lógico (tenant) con acceso estrictamente delimitado.</li>
              <li>Las consultas a la base de datos incluyen siempre un filtro obligatorio por clínica que no puede ser omitido.</li>
              <li>El personal de soporte técnico del Proveedor no tiene acceso a datos de pacientes individuales.</li>
              <li>Los pacientes que atiendan en múltiples clínicas que usan la Plataforma tienen perfiles separados e independientes en cada una.</li>
              <li>Las estadísticas y reportes que ve cada clínica solo incluyen sus propios datos.</li>
            </ul>
          </Section>

          <Section title="6. Conservación de datos">
            <p>
              Los datos se conservan por los plazos mínimos exigidos por la legislación aplicable:
            </p>
            <ul className="list-disc list-inside space-y-1.5">
              <li><strong>Historia clínica:</strong> 15 años desde la última atención (Ley 26.529, Argentina). En otras jurisdicciones se aplica la normativa local correspondiente.</li>
              <li><strong>Prescripciones médicas:</strong> 5 años.</li>
              <li><strong>Registros de facturación:</strong> 10 años (conforme normativa fiscal).</li>
              <li><strong>Logs de auditoría técnica:</strong> 3 años.</li>
              <li><strong>Datos de cuenta (usuarios desactivados):</strong> 30 días tras la desactivación, luego anonimización.</li>
              <li><strong>Datos tras cancelación del servicio:</strong> 30 días disponibles para exportación, luego eliminación permanente.</li>
            </ul>
          </Section>

          <Section title="7. Transferencias internacionales de datos">
            <p>
              La infraestructura de la Plataforma puede operar en servidores ubicados en distintas
              regiones geográficas. En caso de que datos de usuarios en la Unión Europea sean
              transferidos fuera del EEE, el Proveedor garantiza protecciones adecuadas mediante:
            </p>
            <ul className="list-disc list-inside space-y-1.5">
              <li>Cláusulas Contractuales Tipo (CCT) aprobadas por la Comisión Europea.</li>
              <li>Transferencia a países con decisión de adecuación reconocida.</li>
              <li>Mecanismos técnicos de cifrado y seudonimización que minimizan el riesgo.</li>
            </ul>
          </Section>

          <Section title="8. Derechos de los interesados">
            <p>
              Según la legislación aplicable, los titulares de los datos tienen derecho a:
            </p>
            <div className="grid sm:grid-cols-2 gap-3 mt-2">
              {[
                { title: "Acceso", desc: "Conocer qué datos tenemos sobre vos y cómo los usamos." },
                { title: "Rectificación", desc: "Corregir datos inexactos o incompletos." },
                { title: "Supresión", desc: "Solicitar el borrado de datos (sujeto a obligaciones legales de retención)." },
                { title: "Portabilidad", desc: "Recibir tus datos en formato legible por máquina (CSV, JSON)." },
                { title: "Oposición", desc: "Oponerte al tratamiento de datos en determinadas circunstancias." },
                { title: "Limitación", desc: "Solicitar la restricción del tratamiento en casos específicos." },
              ].map(({ title, desc }) => (
                <div key={title} className="bg-ink-50 border border-ink-200 rounded-lg px-3 py-2">
                  <div className="font-semibold text-sm text-ink-800">{title}</div>
                  <div className="text-xs text-ink-600">{desc}</div>
                </div>
              ))}
            </div>
            <p className="mt-3">
              Para ejercer cualquiera de estos derechos, los pacientes deben dirigirse en primera
              instancia a la institución de salud que los atiende. También pueden contactar al
              Proveedor en <strong>{CONTACT_EMAIL}</strong>.
            </p>
            <p>
              En Argentina, la autoridad de control es la <strong>Agencia de Acceso a la Información
              Pública (AAIP)</strong>. En la UE, la autoridad competente es la de protección de datos
              del Estado miembro donde reside el interesado.
            </p>
          </Section>

          <Section title="9. Seguridad técnica">
            <ul className="list-disc list-inside space-y-1.5">
              <li><strong>Autenticación:</strong> JWT con tokens de acceso (15 min) y refresh (30 días), soporte de autenticación de dos factores (TOTP).</li>
              <li><strong>Cifrado en tránsito:</strong> TLS 1.2+ obligatorio en todos los endpoints.</li>
              <li><strong>Auditoría PHI:</strong> Cada acceso a historia clínica, prescripción o documento médico queda registrado (usuario, paciente, acción, timestamp, IP).</li>
              <li><strong>Control de acceso:</strong> Basado en roles (RBAC) con verificación de tenant en cada operación.</li>
              <li><strong>Rate limiting:</strong> Protección contra ataques de fuerza bruta y abuso de API.</li>
              <li><strong>Backups:</strong> Copias de seguridad automáticas con retención de 30 días.</li>
              <li><strong>Notificación de brechas:</strong> En caso de violación de seguridad que afecte a datos personales, se notificará a los afectados en los plazos establecidos por la regulación aplicable (72 horas a la autoridad de control bajo GDPR).</li>
            </ul>
          </Section>

          <Section title="10. Cookies y tecnologías similares">
            <p>
              La Plataforma utiliza cookies estrictamente necesarias para el funcionamiento de la
              sesión (autenticación) y no utiliza cookies de seguimiento o publicidad de terceros.
            </p>
            <p>
              Las cookies de sesión se eliminan automáticamente al cerrar el navegador.
              Los tokens de refresh tienen una expiración configurable (por defecto 30 días).
            </p>
          </Section>

          <Section title="11. Menores de edad">
            <p>
              Para el tratamiento de datos de pacientes menores de edad, se requiere el consentimiento
              expreso del padre, madre o tutor legal. El registro de menores en la Plataforma debe
              realizarse por el responsable legal, quien asume la responsabilidad de la información
              proporcionada.
            </p>
          </Section>

          <Section title="12. Cambios a esta política">
            <p>
              Esta Política puede actualizarse. Los cambios materiales serán notificados con al
              menos 30 días de anticipación por correo electrónico y/o aviso en la Plataforma.
              La fecha de última actualización al inicio del documento indica la versión vigente.
            </p>
          </Section>

          <Section title="13. Contacto">
            <div className="bg-ink-50 border border-ink-200 rounded-lg px-4 py-3 text-sm">
              <p className="font-semibold text-ink-800 mb-2">Delegado de Protección de Datos (DPO)</p>
              <p>{COMPANY}</p>
              <p>Email: <a href={`mailto:${CONTACT_EMAIL}`} className="text-brand-600 underline">{CONTACT_EMAIL}</a></p>
              <p className="text-ink-500 text-xs mt-2">Tiempo de respuesta máximo: 72 horas hábiles</p>
            </div>
          </Section>
        </div>

        <p className="text-center text-xs text-ink-400 mt-8">
          © {new Date().getFullYear()} {COMPANY} · Todos los derechos reservados ·{" "}
          <Link to="/terms" className="underline hover:text-brand-600">Términos y Condiciones</Link>
        </p>
      </div>
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="text-lg font-bold text-ink-900 mb-3 border-b border-ink-100 pb-2">{title}</h2>
      <div className="text-sm text-ink-700 space-y-3 leading-relaxed">{children}</div>
    </section>
  );
}
