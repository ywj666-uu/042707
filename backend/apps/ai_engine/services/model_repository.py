import os
import json
import torch
import hashlib
import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple, Type
from dataclasses import dataclass, asdict
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class ModelType(Enum):
    UTILIZATION_PREDICTOR = 'utilization_predictor'
    PRICING_ENGINE = 'pricing_engine'
    BAYESIAN_NETWORK = 'bayesian_network'
    REINFORCEMENT_LEARNING = 'reinforcement_learning'
    RECOMMENDATION = 'recommendation'


@dataclass
class ModelMetadata:
    model_id: str
    model_name: str
    model_type: str
    version: int
    created_at: str
    updated_at: str
    description: str
    author: str
    status: str
    metrics: Dict[str, Any]
    hyperparameters: Dict[str, Any]
    training_samples: int
    device: str
    tags: List[str]
    dependencies: Dict[str, str]
    checksum: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ModelMetadata':
        return cls(**data)


class ModelStorageFormat(Enum):
    JSON = 'json'
    ONNX = 'onnx'
    TORCH = 'torch'
    SAFETENSORS = 'safetensors'


class ModelRepository:
    _instance: Optional['ModelRepository'] = None
    
    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(
        self,
        base_path: str = None,
        default_format: ModelStorageFormat = ModelStorageFormat.TORCH
    ):
        if hasattr(self, '_initialized') and self._initialized:
            return
        
        self._base_path = Path(base_path) if base_path else Path(__file__).parent.parent / 'models'
        self._base_path.mkdir(parents=True, exist_ok=True)
        
        self._default_format = default_format
        self._registry_path = self._base_path / 'registry.json'
        self._model_registry: Dict[str, ModelMetadata] = {}
        
        self._load_registry()
        self._initialized = True
        
        logger.info(f"ModelRepository initialized at {self._base_path}")
    
    def _load_registry(self) -> None:
        if self._registry_path.exists():
            try:
                with open(self._registry_path, 'r', encoding='utf-8') as f:
                    registry_data = json.load(f)
                    self._model_registry = {
                        model_id: ModelMetadata.from_dict(meta)
                        for model_id, meta in registry_data.items()
                    }
                logger.info(f"Loaded {len(self._model_registry)} models from registry")
            except Exception as e:
                logger.error(f"Failed to load registry: {e}")
                self._model_registry = {}
    
    def _save_registry(self) -> None:
        try:
            registry_data = {
                model_id: meta.to_dict()
                for model_id, meta in self._model_registry.items()
            }
            with open(self._registry_path, 'w', encoding='utf-8') as f:
                json.dump(registry_data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Failed to save registry: {e}")
    
    def _generate_model_id(
        self,
        model_name: str,
        model_type: ModelType
    ) -> str:
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        hash_input = f"{model_name}_{model_type.value}_{timestamp}"
        hash_suffix = hashlib.md5(hash_input.encode()).hexdigest()[:8]
        return f"{model_type.value}_{timestamp}_{hash_suffix}"
    
    def _calculate_checksum(self, file_path: Path) -> str:
        hasher = hashlib.sha256()
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                hasher.update(chunk)
        return hasher.hexdigest()
    
    def _get_model_dir(self, model_id: str) -> Path:
        return self._base_path / model_id
    
    def save_model(
        self,
        model: Any,
        model_name: str,
        model_type: ModelType,
        description: str = "",
        author: str = "system",
        metrics: Dict[str, Any] = None,
        hyperparameters: Dict[str, Any] = None,
        training_samples: int = 0,
        tags: List[str] = None,
        storage_format: ModelStorageFormat = None
    ) -> Tuple[str, ModelMetadata]:
        format_to_use = storage_format or self._default_format
        
        model_id = self._generate_model_id(model_name, model_type)
        model_dir = self._get_model_dir(model_id)
        model_dir.mkdir(parents=True, exist_ok=True)
        
        model_file_name = f"model.{format_to_use.value}"
        model_file_path = model_dir / model_file_name
        
        try:
            if format_to_use == ModelStorageFormat.ONNX:
                self._save_as_onnx(model, model_file_path, hyperparameters)
            elif format_to_use == ModelStorageFormat.JSON:
                self._save_as_json(model, model_file_path)
            elif format_to_use == ModelStorageFormat.SAFETENSORS:
                self._save_as_safetensors(model, model_file_path)
            else:
                torch.save({
                    'model_state_dict': model.state_dict() if hasattr(model, 'state_dict') else model,
                    'hyperparameters': hyperparameters or {},
                    'saved_at': datetime.now().isoformat()
                }, model_file_path)
            
            checksum = self._calculate_checksum(model_file_path)
            
            metadata = ModelMetadata(
                model_id=model_id,
                model_name=model_name,
                model_type=model_type.value,
                version=len([m for m in self._model_registry.values() 
                          if m.model_name == model_name]) + 1,
                created_at=datetime.now().isoformat(),
                updated_at=datetime.now().isoformat(),
                description=description,
                author=author,
                status='active',
                metrics=metrics or {},
                hyperparameters=hyperparameters or {},
                training_samples=training_samples,
                device=str(torch.device('cuda' if torch.cuda.is_available() else 'cpu')),
                tags=tags or [],
                dependencies={
                    'pytorch_version': torch.__version__,
                    'storage_format': format_to_use.value
                },
                checksum=checksum
            )
            
            self._model_registry[model_id] = metadata
            self._save_registry()
            
            config_file_path = model_dir / 'config.json'
            with open(config_file_path, 'w', encoding='utf-8') as f:
                json.dump({
                    'model_id': model_id,
                    'model_name': model_name,
                    'model_type': model_type.value,
                    'storage_format': format_to_use.value,
                    'model_file': model_file_name,
                    'created_at': datetime.now().isoformat()
                }, f, indent=2, ensure_ascii=False)
            
            logger.info(f"Model saved: {model_id}")
            return model_id, metadata
            
        except Exception as e:
            logger.error(f"Failed to save model: {e}")
            if model_dir.exists():
                shutil.rmtree(model_dir)
            raise
    
    def _save_as_onnx(
        self,
        model: Any,
        file_path: Path,
        hyperparameters: Dict[str, Any] = None
    ) -> None:
        if not hasattr(model, 'state_dict'):
            raise ValueError("Model must have state_dict method for ONNX export")
        
        input_size = hyperparameters.get('input_size', 20) if hyperparameters else 20
        dummy_input = torch.randn(1, 14, input_size)
        
        torch.onnx.export(
            model,
            dummy_input,
            str(file_path),
            export_params=True,
            opset_version=11,
            do_constant_folding=True,
            input_names=['input'],
            output_names=['output'],
            dynamic_axes={
                'input': {0: 'batch_size'},
                'output': {0: 'batch_size'}
            }
        )
        logger.info(f"Model exported to ONNX: {file_path}")
    
    def _save_as_json(
        self,
        model: Any,
        file_path: Path
    ) -> None:
        if hasattr(model, 'state_dict'):
            state_dict = model.state_dict()
            serializable_state = {}
            for key, value in state_dict.items():
                if isinstance(value, torch.Tensor):
                    serializable_state[key] = {
                        'type': 'tensor',
                        'shape': list(value.shape),
                        'data': value.cpu().numpy().tolist()
                    }
                else:
                    serializable_state[key] = value
        else:
            serializable_state = model
        
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(serializable_state, f, indent=2)
        
        logger.info(f"Model saved as JSON: {file_path}")
    
    def _save_as_safetensors(
        self,
        model: Any,
        file_path: Path
    ) -> None:
        try:
            from safetensors.torch import save_file
            if hasattr(model, 'state_dict'):
                state_dict = model.state_dict()
                save_file(state_dict, str(file_path))
                logger.info(f"Model saved as SafeTensors: {file_path}")
            else:
                raise ValueError("Model must have state_dict method for SafeTensors export")
        except ImportError:
            logger.warning("safetensors not installed, falling back to torch format")
            torch.save(model, str(file_path))
    
    def load_model(
        self,
        model_id: str,
        model_class: Type = None
    ) -> Tuple[Any, ModelMetadata]:
        if model_id not in self._model_registry:
            raise ValueError(f"Model not found: {model_id}")
        
        metadata = self._model_registry[model_id]
        model_dir = self._get_model_dir(model_id)
        
        config_file_path = model_dir / 'config.json'
        if not config_file_path.exists():
            raise ValueError(f"Config file not found for model: {model_id}")
        
        with open(config_file_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        model_file_name = config.get('model_file', 'model.torch')
        model_file_path = model_dir / model_file_name
        
        if not model_file_path.exists():
            raise ValueError(f"Model file not found: {model_file_path}")
        
        actual_checksum = self._calculate_checksum(model_file_path)
        if metadata.checksum and actual_checksum != metadata.checksum:
            logger.warning(f"Checksum mismatch for model {model_id}")
        
        storage_format = config.get('storage_format', 'torch')
        
        try:
            if storage_format == 'onnx':
                model = self._load_onnx_model(model_file_path, metadata)
            elif storage_format == 'json':
                model = self._load_json_model(model_file_path, model_class)
            elif storage_format == 'safetensors':
                model = self._load_safetensors_model(model_file_path, model_class)
            else:
                model_data = torch.load(model_file_path, map_location='cpu')
                if model_class:
                    model = model_class(**metadata.hyperparameters)
                    if hasattr(model, 'load_state_dict') and 'model_state_dict' in model_data:
                        model.load_state_dict(model_data['model_state_dict'])
                else:
                    model = model_data
            
            logger.info(f"Model loaded: {model_id}")
            return model, metadata
            
        except Exception as e:
            logger.error(f"Failed to load model: {e}")
            raise
    
    def _load_onnx_model(
        self,
        file_path: Path,
        metadata: ModelMetadata
    ) -> Any:
        try:
            import onnx
            import onnxruntime as ort
            
            model = onnx.load(str(file_path))
            onnx.checker.check_model(model)
            
            providers = ['CUDAExecutionProvider', 'CPUExecutionProvider'] if torch.cuda.is_available() else ['CPUExecutionProvider']
            session = ort.InferenceSession(str(file_path), providers=providers)
            
            return session
        except ImportError:
            logger.warning("ONNX runtime not installed, returning raw model")
            return file_path
    
    def _load_json_model(
        self,
        file_path: Path,
        model_class: Type = None
    ) -> Any:
        with open(file_path, 'r', encoding='utf-8') as f:
            serializable_state = json.load(f)
        
        if model_class and hasattr(model_class, 'state_dict'):
            state_dict = {}
            for key, value in serializable_state.items():
                if isinstance(value, dict) and value.get('type') == 'tensor':
                    state_dict[key] = torch.tensor(value['data'])
                else:
                    state_dict[key] = value
            
            model = model_class()
            if hasattr(model, 'load_state_dict'):
                model.load_state_dict(state_dict)
            return model
        
        return serializable_state
    
    def _load_safetensors_model(
        self,
        file_path: Path,
        model_class: Type = None
    ) -> Any:
        try:
            from safetensors.torch import load_file
            
            state_dict = load_file(str(file_path))
            
            if model_class:
                model = model_class()
                if hasattr(model, 'load_state_dict'):
                    model.load_state_dict(state_dict)
                return model
            
            return state_dict
        except ImportError:
            logger.warning("safetensors not installed, falling back to torch load")
            return torch.load(str(file_path), map_location='cpu')
    
    def list_models(
        self,
        model_type: str = None,
        model_name: str = None,
        status: str = None
    ) -> List[Dict[str, Any]]:
        models = []
        
        for model_id, metadata in self._model_registry.items():
            if model_type and metadata.model_type != model_type:
                continue
            if model_name and metadata.model_name != model_name:
                continue
            if status and metadata.status != status:
                continue
            
            models.append({
                'model_id': model_id,
                'model_name': metadata.model_name,
                'model_type': metadata.model_type,
                'version': metadata.version,
                'status': metadata.status,
                'created_at': metadata.created_at,
                'metrics': metadata.metrics,
                'tags': metadata.tags
            })
        
        return sorted(models, key=lambda x: x['created_at'], reverse=True)
    
    def get_latest_version(
        self,
        model_name: str
    ) -> Optional[ModelMetadata]:
        versions = [
            meta for meta in self._model_registry.values()
            if meta.model_name == model_name and meta.status == 'active'
        ]
        
        if not versions:
            return None
        
        return max(versions, key=lambda x: x.version)
    
    def archive_model(
        self,
        model_id: str
    ) -> bool:
        if model_id not in self._model_registry:
            return False
        
        self._model_registry[model_id].status = 'archived'
        self._model_registry[model_id].updated_at = datetime.now().isoformat()
        self._save_registry()
        
        logger.info(f"Model archived: {model_id}")
        return True
    
    def delete_model(
        self,
        model_id: str
    ) -> bool:
        if model_id not in self._model_registry:
            return False
        
        model_dir = self._get_model_dir(model_id)
        
        try:
            if model_dir.exists():
                shutil.rmtree(model_dir)
            
            del self._model_registry[model_id]
            self._save_registry()
            
            logger.info(f"Model deleted: {model_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete model: {e}")
            return False
    
    def get_model_info(
        self,
        model_id: str
    ) -> Optional[Dict[str, Any]]:
        if model_id not in self._model_registry:
            return None
        
        metadata = self._model_registry[model_id]
        model_dir = self._get_model_dir(model_id)
        
        info = metadata.to_dict()
        
        if model_dir.exists():
            info['model_path'] = str(model_dir)
            model_files = list(model_dir.glob('*'))
            info['files'] = [
                {
                    'name': f.name,
                    'size_bytes': f.stat().st_size,
                    'modified': datetime.fromtimestamp(f.stat().st_mtime).isoformat()
                }
                for f in model_files
            ]
        
        return info
    
    def get_total_models(self) -> int:
        return len(self._model_registry)
    
    def get_statistics(self) -> Dict[str, Any]:
        stats = {
            'total_models': len(self._model_registry),
            'by_type': {},
            'by_status': {
                'active': 0,
                'archived': 0,
                'deprecated': 0
            },
            'total_versions': 0
        }
        
        for meta in self._model_registry.values():
            model_type = meta.model_type
            if model_type not in stats['by_type']:
                stats['by_type'][model_type] = 0
            stats['by_type'][model_type] += 1
            
            if meta.status in stats['by_status']:
                stats['by_status'][meta.status] += 1
            
            stats['total_versions'] = max(stats['total_versions'], meta.version)
        
        return stats


model_repository = ModelRepository()


def get_model_repository() -> ModelRepository:
    return model_repository
