import { ArrowLeft, FileText, Shield, Scale, AlertTriangle } from "lucide-react";
import { Link } from "react-router-dom";

const LAST_UPDATED = "7 de junio de 2026";
const PLATFORM = "Clinix Health Suite";
const COMPANY = "Clinix Health Technologies S.A.";
const CONTACT_EMAIL = "legal@clinix.health";

export default function TermsAndConditions() {
  return (
    <div className="min-h-screen bg-ink-50">
      <div className="max-w-4xl mx-auto px-4 py-10">
        {/* Header */}
        <div className="mb-8">
          <Link to="/" className="inline-flex items-center gap-2 text-sm text-ink-500 hover:text-brand-600 mb-6">
            <ArrowLeft className="w-4 h-4" /> Volver al inicio
          </Link>
          <div className="flex items-center gap-3 mb-2">
            <Scale className="w-7 h-7 text-brand-600" />
            <h1 className="text-3xl font-extrabold">Términos y Condiciones de Uso</h1>
          </div>
          <p className="text-ink-500 text-sm">
            Última actualización: {LAST_UPDATED} · Plataforma: {PLATFORM}
          </p>
        </div>

        <div className="card prose prose-sm max-w-none space-y-8">
          {/* Summary box */}
          <div className="bg-brand-50 border border-brand-200 rounded-xl px-5 py-4">
            <div className="flex items-start gap-2">
              <FileText className="w-5 h-5 text-brand-600 flex-shrink-0 mt-0.5" />
              <div>
                <div className="font-bold text-brand-800 mb-1">Resumen ejecutivo</div>
                <ul className="text-sm text-brand-700 space-y-1 list-disc list-inside">
                  <li>Esta plataforma procesa datos médicos sensibles — leemos e implementamos las leyes de privacidad aplicables.</li>
                  <li>Los datos de cada clínica están estrictamente aislados y nunca se comparten entre tenants.</li>
                  <li>El acceso a datos de salud está protegido por controles de rol, auditoría continua y cifrado.</li>
                  <li>Cumplimos con HIPAA (EE.UU.), GDPR (Europa) y la Ley 25.326 (Argentina) donde corresponda.</li>
                </ul>
              </div>
            </div>
          </div>

          <Section title="1. Partes e identificación">
            <p>
              Los presentes Términos y Condiciones (en adelante "Términos") regulan el acceso y uso de
              la plataforma <strong>{PLATFORM}</strong> (en adelante "la Plataforma"), operada por{" "}
              <strong>{COMPANY}</strong> (en adelante "el Proveedor").
            </p>
            <p>
              Al registrarse, acceder o utilizar la Plataforma, el usuario (ya sea como administrador
              de clínica, profesional de la salud o paciente, en adelante "el Usuario") acepta
              íntegramente estos Términos. Si no está de acuerdo, deberá abstenerse de utilizar la
              Plataforma.
            </p>
          </Section>

          <Section title="2. Descripción del servicio">
            <p>
              {PLATFORM} es un sistema de gestión clínica de modalidad Software como Servicio (SaaS)
              que permite a instituciones de salud (clínicas, consultorios, centros médicos) gestionar
              turnos, historias clínicas electrónicas, prescripciones médicas, facturación, inventario
              y comunicación con pacientes.
            </p>
            <p>
              El Proveedor se reserva el derecho de modificar, suspender o discontinuar funcionalidades
              de la Plataforma en cualquier momento, con previo aviso razonable al Usuario.
            </p>
          </Section>

          <Section title="3. Registro y cuentas de usuario">
            <ol className="list-decimal list-inside space-y-2">
              <li>El Usuario debe proporcionar información veraz, completa y actualizada al momento del registro.</li>
              <li>El Usuario es responsable de mantener la confidencialidad de sus credenciales de acceso.</li>
              <li>Cada sesión es personal e intransferible. Se prohíbe compartir credenciales.</li>
              <li>El Usuario debe notificar al Proveedor de manera inmediata ante cualquier uso no autorizado de su cuenta.</li>
              <li>El Proveedor puede suspender cuentas ante indicios de uso fraudulento, abusivo o ilegal.</li>
              <li>Los administradores de clínica son responsables de las cuentas de su equipo y de la adecuada formación en materia de privacidad y seguridad.</li>
            </ol>
          </Section>

          <Section title="4. Protección de datos personales y datos de salud">
            <div className="bg-amber-50 border border-amber-200 rounded-lg px-4 py-3 mb-3">
              <div className="flex items-center gap-2 font-semibold text-amber-800 mb-1">
                <Shield className="w-4 h-4" /> Datos sensibles de salud
              </div>
              <p className="text-amber-700 text-sm">
                Los datos de historia clínica, diagnósticos, prescripciones y toda información
                médica constituyen datos sensibles y reciben el más alto nivel de protección
                disponible en la plataforma.
              </p>
            </div>
            <ol className="list-decimal list-inside space-y-2">
              <li><strong>Aislamiento multi-tenant:</strong> Los datos de cada clínica están completamente aislados. Ningún usuario de una clínica puede acceder a datos de otra institución, ni siquiera de forma agregada.</li>
              <li><strong>Control de acceso basado en roles:</strong> Cada usuario accede únicamente a la información correspondiente a su rol (médico, recepcionista, paciente, administrador). El acceso se registra en un log de auditoría.</li>
              <li><strong>Superadministrador:</strong> El personal de soporte del Proveedor no tiene acceso a datos de pacientes individuales (PHI). Solo puede acceder a métricas agregadas y datos de configuración de cuentas.</li>
              <li><strong>Cifrado:</strong> Los datos en tránsito están cifrados con TLS 1.2+. Los datos en reposo son cifrados mediante los mecanismos del proveedor de infraestructura.</li>
              <li><strong>Retención:</strong> Los datos médicos se conservan por el período mínimo exigido por la legislación aplicable (en Argentina, 15 años para historias clínicas según Ley 26.529).</li>
              <li><strong>GDPR:</strong> Los usuarios en el Espacio Económico Europeo tienen derechos de acceso, rectificación, supresión y portabilidad de sus datos. Para ejercer estos derechos, contactar a {CONTACT_EMAIL}.</li>
              <li><strong>HIPAA:</strong> Para operaciones en territorio estadounidense, el Proveedor actúa como Business Associate (BA) y puede suscribir un Business Associate Agreement (BAA) a pedido.</li>
              <li><strong>Ley 25.326 (Argentina):</strong> El tratamiento de datos personales se ajusta a la normativa argentina de protección de datos, siendo el responsable del tratamiento la institución de salud adherida, y el Proveedor actuando como encargado del tratamiento.</li>
            </ol>
          </Section>

          <Section title="5. Uso permitido y prohibiciones">
            <p><strong>El Usuario se compromete a:</strong></p>
            <ul className="list-disc list-inside space-y-1 mb-3">
              <li>Utilizar la Plataforma exclusivamente para los fines médicos y administrativos para los que fue diseñada.</li>
              <li>Garantizar la veracidad e integridad de los datos cargados.</li>
              <li>Cumplir con las normativas profesionales y éticas aplicables al ejercicio de la medicina.</li>
              <li>Obtener el consentimiento informado del paciente antes de registrar sus datos médicos.</li>
            </ul>
            <p><strong>Queda expresamente prohibido:</strong></p>
            <ul className="list-disc list-inside space-y-1">
              <li>Intentar acceder a datos de otras clínicas o pacientes que no sean propios.</li>
              <li>Utilizar la Plataforma para actividades ilícitas, fraudulentas o contrarias a la ética médica.</li>
              <li>Realizar ingeniería inversa, descompilar o intentar obtener el código fuente de la Plataforma.</li>
              <li>Cargar, transmitir o almacenar contenido que infrinja derechos de terceros o la ley.</li>
              <li>Realizar pruebas de penetración, ataques de denegación de servicio o cualquier otra acción que comprometa la seguridad de la Plataforma sin autorización expresa del Proveedor.</li>
              <li>Automatizar el acceso mediante bots o scripts no autorizados.</li>
            </ul>
          </Section>

          <Section title="6. Validez de documentos emitidos">
            <p>
              Los documentos generados por la Plataforma (recetas médicas, certificados, historias
              clínicas) tienen validez según la legislación aplicable en cada jurisdicción.
              El Proveedor facilita la generación técnica de dichos documentos pero no asume
              responsabilidad por su validez legal en jurisdicciones específicas.
            </p>
            <p>
              Los médicos y profesionales de la salud son los únicos responsables del contenido
              clínico de los documentos que emiten a través de la Plataforma. El Proveedor
              proporciona la herramienta tecnológica pero no ejerce control editorial sobre el
              contenido médico.
            </p>
            <p>
              Cada certificado médico emitido contiene un número de serie único (CERT-XXXXXXXX)
              que permite su verificación. La revocación de un certificado invalida su vigencia
              y queda registrada en el sistema con trazabilidad completa.
            </p>
          </Section>

          <Section title="7. Disponibilidad y nivel de servicio (SLA)">
            <p>
              El Proveedor procura mantener la Plataforma disponible 24 horas, 7 días a la semana,
              con un objetivo de disponibilidad mensual del 99.5%. Los períodos de mantenimiento
              programados serán notificados con al menos 48 horas de anticipación.
            </p>
            <p>
              El Proveedor no garantiza la disponibilidad continua e ininterrumpida del servicio
              y no será responsable por daños derivados de interrupciones fuera de su control
              (fuerza mayor, fallas de terceros proveedores de infraestructura, etc.).
            </p>
          </Section>

          <Section title="8. Responsabilidad y limitación de daños">
            <div className="bg-rose-50 border border-rose-200 rounded-lg px-4 py-3 mb-3">
              <div className="flex items-center gap-2 font-semibold text-rose-800 mb-1">
                <AlertTriangle className="w-4 h-4" /> Importante
              </div>
              <p className="text-rose-700 text-sm">
                La Plataforma es una herramienta de gestión clínica. No es un sistema de soporte
                vital ni un dispositivo médico. Las decisiones clínicas son responsabilidad exclusiva
                del profesional de la salud.
              </p>
            </div>
            <p>
              El Proveedor no será responsable por daños indirectos, incidentales, especiales o
              consecuentes derivados del uso de la Plataforma, incluyendo pérdida de datos, lucro
              cesante o daño reputacional, salvo en casos de dolo o culpa grave del Proveedor.
            </p>
            <p>
              La responsabilidad máxima del Proveedor frente al Usuario, por cualquier causa,
              se limita al importe facturado en los últimos tres (3) meses de servicio.
            </p>
          </Section>

          <Section title="9. Propiedad intelectual">
            <p>
              Todos los derechos de propiedad intelectual sobre la Plataforma, incluyendo software,
              diseño, marcas, logotipos y documentación, son propiedad exclusiva del Proveedor
              o de sus licenciantes.
            </p>
            <p>
              El Usuario conserva todos los derechos sobre los datos que carga en la Plataforma.
              El Proveedor obtiene únicamente una licencia limitada para procesar dichos datos
              con el fin de prestar el servicio contratado.
            </p>
          </Section>

          <Section title="10. Facturación y cancelación">
            <ol className="list-decimal list-inside space-y-2">
              <li>Los planes de servicio y sus precios están disponibles en la sección de facturación de la Plataforma.</li>
              <li>El pago se realiza por adelantado, según el ciclo de facturación contratado (mensual o anual).</li>
              <li>La cancelación puede realizarse en cualquier momento; el servicio permanecerá activo hasta el final del período facturado.</li>
              <li>Ante falta de pago, el Proveedor podrá suspender el acceso previa notificación de 5 días hábiles.</li>
              <li>Ante cancelación definitiva, el Usuario tiene derecho a exportar todos sus datos en formato estándar durante 30 días corridos.</li>
            </ol>
          </Section>

          <Section title="11. Confidencialidad">
            <p>
              Ambas partes se comprometen a mantener la confidencialidad de la información intercambiada
              durante la relación comercial y a no divulgarla a terceros sin consentimiento previo y
              escrito de la otra parte, salvo requerimiento judicial o regulatorio.
            </p>
            <p>
              Esta obligación subsiste durante 5 años después de la terminación del contrato de servicio.
            </p>
          </Section>

          <Section title="12. Modificaciones a los Términos">
            <p>
              El Proveedor puede modificar estos Términos en cualquier momento. Los cambios materiales
              serán notificados al Usuario con al menos 30 días de anticipación mediante correo
              electrónico y/o aviso en la Plataforma.
            </p>
            <p>
              El uso continuado de la Plataforma tras la fecha de vigencia de los nuevos Términos
              implica la aceptación de los mismos.
            </p>
          </Section>

          <Section title="13. Legislación aplicable y jurisdicción">
            <p>
              Estos Términos se rigen por las leyes de la República Argentina. Ante cualquier
              controversia, las partes se someten a la jurisdicción de los Tribunales Ordinarios
              de la Ciudad Autónoma de Buenos Aires, con renuncia expresa a cualquier otro fuero
              que pudiera corresponder.
            </p>
            <p>
              Para clientes en la Unión Europea, se aplican adicionalmente las disposiciones del
              GDPR y la ley de protección de datos del Estado miembro correspondiente.
            </p>
          </Section>

          <Section title="14. Contacto">
            <p>
              Para consultas sobre estos Términos, privacidad de datos o ejercicio de derechos,
              contactar a:
            </p>
            <div className="bg-ink-50 border border-ink-200 rounded-lg px-4 py-3 text-sm font-mono">
              {COMPANY}<br />
              Delegado de Protección de Datos (DPO)<br />
              Email: {CONTACT_EMAIL}<br />
              Tiempo de respuesta: 72 horas hábiles
            </div>
          </Section>
        </div>

        <p className="text-center text-xs text-ink-400 mt-8">
          © {new Date().getFullYear()} {COMPANY} · Todos los derechos reservados ·{" "}
          <Link to="/legal/privacy" className="underline hover:text-brand-600">Política de Privacidad</Link>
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
