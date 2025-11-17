"""
ClipControl Backend - API Principal
"""
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from typing import List, Optional
from datetime import datetime
import bcrypt

from config import settings
from database import get_supabase
from models import (
    LoginRequest, LoginResponse, MessageResponse,
    EmpleadoCreate, EmpleadoUpdate, Empleado,
    EntregaCreate, Entrega,
    ValidarRetiroRequest, ValidarRetiroResponse,
    PeriodoCreate, Periodo,
    EstadisticasResponse
)

# Inicializar FastAPI
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    debug=settings.DEBUG
)

# Configurar CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS if settings.CORS_ORIGINS[0] else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==========================================
# RUTAS DE SALUD Y BIENVENIDA
# ==========================================

@app.get("/")
def read_root():
    """Ruta raíz - Bienvenida"""
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running",
        "message": "API de ClipControl funcionando correctamente"
    }

@app.get("/health")
def health_check():
    """Verificar estado de la API"""
    try:
        supabase = get_supabase()
        result = supabase.table("sucursales").select("count", count="exact").execute()
        return {
            "status": "healthy",
            "database": "connected",
            "timestamp": str(datetime.now())
        }
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "error": str(e)}
        )

# ==========================================
# AUTENTICACIÓN
# ==========================================

@app.post("/api/auth/login", response_model=LoginResponse)
def login(credentials: LoginRequest):
    """Login de usuario (admin o guardia)"""
    try:
        supabase = get_supabase()
        
        # Buscar usuario
        result = supabase.table("usuarios").select("*").eq("username", credentials.username).execute()
        
        if not result.data or len(result.data) == 0:
            raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")
        
        user = result.data[0]
        
        # Verificar contraseña
        password_match = bcrypt.checkpw(
            credentials.password.encode('utf-8'),
            user['password_hash'].encode('utf-8')
        )
        
        if not password_match:
            raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")
        
        if not user.get('activo', True):
            raise HTTPException(status_code=401, detail="Usuario inactivo")
        
        # Actualizar último acceso
        supabase.table("usuarios").update({
            "ultimo_acceso": datetime.now().isoformat()
        }).eq("id", user['id']).execute()
        
        # Generar token
        token = f"token_{user['id']}_{user['username']}"
        
        # Preparar respuesta
        user_data = {
            "id": user['id'],
            "username": user['username'],
            "rol": user['rol'],
            "nombre_completo": user.get('nombre_completo'),
            "sucursal_id": user.get('sucursal_id')
        }
        
        return LoginResponse(
            access_token=token,
            user=user_data
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error en login: {str(e)}")

        # ==========================================
# EMPLEADOS
# ==========================================

@app.get("/api/empleados", response_model=List[dict])
def get_empleados(
    sucursal_id: Optional[int] = None,
    tipo_contrato: Optional[str] = None,
    activo: Optional[bool] = True,
    skip: int = 0,
    limit: int = 100
):
    """Obtener lista de empleados con filtros"""
    try:
        supabase = get_supabase()
        
        query = supabase.table("v_empleados_completo").select("*")
        
        if activo is not None:
            query = query.eq("activo", activo)
        if sucursal_id:
            query = query.eq("sucursal_id", sucursal_id)
        if tipo_contrato:
            query = query.eq("tipo_contrato", tipo_contrato)
        
        query = query.range(skip, skip + limit - 1)
        
        result = query.execute()
        return result.data
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al obtener empleados: {str(e)}")

@app.get("/api/empleados/{empleado_id}", response_model=dict)
def get_empleado(empleado_id: int):
    """Obtener un empleado por ID"""
    try:
        supabase = get_supabase()
        result = supabase.table("empleados").select("*").eq("id", empleado_id).execute()
        
        if not result.data:
            raise HTTPException(status_code=404, detail="Empleado no encontrado")
        
        return result.data[0]
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

@app.get("/api/empleados/rut/{rut}", response_model=dict)
def get_empleado_by_rut(rut: str):
    """Buscar empleado por RUT"""
    try:
        supabase = get_supabase()
        
        rut_limpio = rut.replace(".", "").replace("-", "")
        
        result = supabase.table("v_empleados_completo").select("*").eq("rut", rut_limpio).execute()
        
        if not result.data:
            raise HTTPException(status_code=404, detail=f"Empleado con RUT {rut} no encontrado")
        
        return result.data[0]
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

@app.post("/api/empleados", response_model=dict)
def create_empleado(empleado: EmpleadoCreate):
    """Crear nuevo empleado"""
    try:
        supabase = get_supabase()
        
        existing = supabase.table("empleados").select("id").eq("rut", empleado.rut).execute()
        if existing.data:
            raise HTTPException(status_code=400, detail="Ya existe un empleado con ese RUT")
        
        result = supabase.table("empleados").insert(empleado.dict()).execute()
        
        if not result.data:
            raise HTTPException(status_code=500, detail="Error al crear empleado")
        
        return result.data[0]
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

@app.put("/api/empleados/{empleado_id}", response_model=dict)
def update_empleado(empleado_id: int, empleado: EmpleadoUpdate):
    """Actualizar empleado"""
    try:
        supabase = get_supabase()
        
        existing = supabase.table("empleados").select("id").eq("id", empleado_id).execute()
        if not existing.data:
            raise HTTPException(status_code=404, detail="Empleado no encontrado")
        
        update_data = {k: v for k, v in empleado.dict().items() if v is not None}
        
        result = supabase.table("empleados").update(update_data).eq("id", empleado_id).execute()
        
        return result.data[0]
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

# ==========================================
# VALIDACIÓN Y ENTREGAS
# ==========================================

@app.post("/api/validar-retiro", response_model=ValidarRetiroResponse)
def validar_retiro(validacion: ValidarRetiroRequest):
    """Validar si un empleado puede retirar"""
    try:
        supabase = get_supabase()
        
        rut_limpio = validacion.rut.replace(".", "").replace("-", "")
        empleado_result = supabase.table("empleados").select("*").eq("rut", rut_limpio).eq("activo", True).execute()
        
        if not empleado_result.data:
            return ValidarRetiroResponse(
                valido=False,
                mensaje=f"Empleado con RUT {validacion.rut} no encontrado o inactivo",
                ya_retiro=False
            )
        
        empleado = empleado_result.data[0]
        
        entrega_result = supabase.table("entregas").select("id, fecha_hora").eq(
            "empleado_id", empleado['id']
        ).eq(
            "periodo_id", validacion.periodo_id
        ).eq(
            "estado", "COMPLETADO"
        ).execute()
        
        if entrega_result.data:
            entrega = entrega_result.data[0]
            return ValidarRetiroResponse(
                valido=False,
                mensaje=f"Este empleado ya retiró el {entrega['fecha_hora']}",
                empleado=empleado,
                ya_retiro=True,
                tipo_caja=None
            )
        
        tipo_caja = "PLANTA" if empleado['tipo_contrato'] == "PLANTA" else "PLAZO_FIJO"
        
        return ValidarRetiroResponse(
            valido=True,
            mensaje="Empleado válido para retiro",
            empleado=empleado,
            ya_retiro=False,
            tipo_caja=tipo_caja
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error en validación: {str(e)}")

@app.post("/api/entregas", response_model=dict)
def crear_entrega(entrega: EntregaCreate):
    """Registrar una nueva entrega"""
    try:
        supabase = get_supabase()
        
        check = supabase.table("entregas").select("id").eq(
            "empleado_id", entrega.empleado_id
        ).eq(
            "periodo_id", entrega.periodo_id
        ).eq(
            "estado", "COMPLETADO"
        ).execute()
        
        if check.data:
            raise HTTPException(status_code=400, detail="Este empleado ya retiró en este período")
        
        result = supabase.table("entregas").insert(entrega.dict()).execute()
        
        if not result.data:
            raise HTTPException(status_code=500, detail="Error al registrar entrega")
        
        return result.data[0]
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

@app.get("/api/entregas", response_model=List[dict])
def get_entregas(
    periodo_id: Optional[int] = None,
    sucursal_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100
):
    """Obtener lista de entregas con filtros"""
    try:
        supabase = get_supabase()
        
        query = supabase.table("v_entregas_completo").select("*")
        
        if periodo_id:
            query = query.eq("periodo_id", periodo_id)
        if sucursal_id:
            query = query.eq("sucursal_id", sucursal_id)
        
        query = query.range(skip, skip + limit - 1)
        query = query.order("fecha_hora", desc=True)
        
        result = query.execute()
        return result.data
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

        # ==========================================
# PERÍODOS
# ==========================================

@app.get("/api/periodos", response_model=List[dict])
def get_periodos(activo: Optional[bool] = None):
    """Obtener lista de períodos"""
    try:
        supabase = get_supabase()
        
        query = supabase.table("periodos_entrega").select("*")
        
        if activo is not None:
            query = query.eq("activo", activo)
        
        query = query.order("fecha_inicio", desc=True)
        
        result = query.execute()
        return result.data
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

@app.get("/api/periodos/activo", response_model=dict)
def get_periodo_activo():
    """Obtener el período activo actual"""
    try:
        supabase = get_supabase()
        
        result = supabase.table("periodos_entrega").select("*").eq("activo", True).execute()
        
        if not result.data:
            raise HTTPException(status_code=404, detail="No hay período activo")
        
        return result.data[0]
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

@app.post("/api/periodos", response_model=dict)
def create_periodo(periodo: PeriodoCreate):
    """Crear nuevo período de entrega"""
    try:
        supabase = get_supabase()
        
        result = supabase.table("periodos_entrega").insert(periodo.dict()).execute()
        
        if not result.data:
            raise HTTPException(status_code=500, detail="Error al crear período")
        
        return result.data[0]
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

# ==========================================
# ESTADÍSTICAS
# ==========================================

@app.get("/api/estadisticas/{periodo_id}", response_model=dict)
def get_estadisticas(periodo_id: int):
    """Obtener estadísticas de un período"""
    try:
        supabase = get_supabase()
        
        result = supabase.table("v_estadisticas_periodo").select("*").eq("periodo_id", periodo_id).execute()
        
        if not result.data:
            raise HTTPException(status_code=404, detail="No hay estadísticas para este período")
        
        return result.data[0]
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

# ==========================================
# SUCURSALES
# ==========================================

@app.get("/api/sucursales", response_model=List[dict])
def get_sucursales():
    """Obtener lista de sucursales"""
    try:
        supabase = get_supabase()
        result = supabase.table("sucursales").select("*").eq("activa", True).execute()
        return result.data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

# ==========================================
# EJECUTAR APLICACIÓN
# ==========================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)